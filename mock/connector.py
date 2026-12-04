"""Mock DS2 Connector: EDC management API v3 and a data plane. TEST DATA only.

Run with: uvicorn mock.connector:app --port 19193
Set MOCK_API_KEY to require it (header X-Api-Key) on the management API.

Datasets are published under the asset ids in the registry, and the paging and
filter parameter names come from it too.
"""

import itertools
import json
import os
import secrets
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, FastAPI, HTTPException, Request, Response

from mock import datasets
from rosetta.catalog.registry import Dataset, Registry, load_registry
from rosetta.config import get_settings
from rosetta.ingest import parse

TEST_DATA_HEADER = "X-Rosetta-Test-Data"
VOCAB = "https://w3id.org/edc/v0.0.1/ns/"

PATHS = {
    "negotiations": "/v3/contractnegotiations/request",
    "agreements": "/v3/contractagreements/request",
    "transfers": "/v3/transferprocesses",
    "state": "/v3/transferprocesses/{id}/state",
    "dataaddress": "/v3/edrs/{id}/dataaddress",
}

# These share one /public address, where only the token picks the data (as a real
# EDC data plane usually does). The others get /public/<asset id>.
SHARED_ENDPOINT = {
    "ctp-cluj-live-vehicle-positions", "cluj-parking", "cluj-airquality-history",
    "gr-crop-yield", "gr-irrigation", "gr-soil-weather",
}

# Row field that each filter looks at.
FILTER_FIELDS = {
    "start_year": "year", "end_year": "year", "project": "dbProject", "prefecture": "prefecture",
    "field": "field_id", "start_date": "timestamp", "end_date": "timestamp", "measurement_type": "measurement_type",
}
DEFAULT_PAGE_SIZE = {"page": 50, "offset": 50, "next": 1000}


def _jsonld(item: dict, start: int) -> dict:
    """Writes each key in a different JSON-LD form, cycling from `start`."""
    out = {}
    forms = itertools.count(start)
    for key, value in item.items():
        if key.startswith("@"):
            out[key] = value
            continue
        form = next(forms) % 5
        if form == 0:
            out[key] = value
        elif form == 1:
            out[f"edc:{key}"] = value
        elif form == 2:
            out[VOCAB + key] = value
        elif form == 3:
            out[key] = {"@value": value}
        else:
            out[key] = [value]
    return out


class MockState:
    """Agreements, transfers and tokens, plus switches that tests use to break things."""

    def __init__(self, registry: Registry):
        self.registry = registry
        self.datasets = {d.id: d for d in registry if d.id in datasets.DATASETS}
        self.agreements: dict[str, str] = {}  # agreement id -> dataset id, oldest first
        self.transfers: dict[str, dict] = {}
        self.tokens: dict[str, str] = {}  # token -> dataset id
        self.polls_before_started = 2
        self.dataaddress_404s = 0  # how many EDR calls answer 404 first
        self.broken_data: set[str] = set()  # dataset ids whose data plane fails
        self.terminated: set[str] = set()  # dataset ids whose transfer is terminated
        self.never_starts: set[str] = set()
        self.requests: list[tuple[str, str, dict]] = []  # method, path, headers
        self.portal_tokens: dict[str, str] = {}  # dataset id -> token handed out by hand
        self._counter = itertools.count(1)
        # One old, superseded agreement first: the client must take the newest.
        if self.datasets:
            self.agreements["syn-agreement-old"] = next(iter(self.datasets))
        for dataset_id in self.datasets:
            self.agreements[f"syn-agreement-{dataset_id}"] = dataset_id

    def portal_token(self, dataset_id: str) -> str:
        """As the DS2 Portal would: a token for /direct/<asset id>. A new one replaces the old."""
        self.portal_tokens[dataset_id] = f"syn-portal-{secrets.token_hex(16)}"
        return self.portal_tokens[dataset_id]

    def number(self) -> int:
        return next(self._counter)

    def expire_tokens(self) -> None:
        self.tokens.clear()

    def provider(self, dataset_id: str) -> str:
        return f"https://provider-{self.datasets[dataset_id].pilot}.syn.example/api/dsp"


def create_app(
    registry: Registry | None = None,
    api_key: str | None = None,
    clock: Callable[[], datetime] | None = None,
    paths: dict[str, str] | None = None,
) -> FastAPI:
    registry = registry or load_registry(get_settings().datasets_file)
    api_key = os.environ.get("MOCK_API_KEY", "") if api_key is None else api_key
    clock = clock or (lambda: datetime.now(UTC))
    paths = {**PATHS, **(paths or {})}
    state = MockState(registry)
    cache: dict[tuple[str, datetime], list[dict]] = {}

    app = FastAPI(title="Mock DS2 Connector (TEST DATA)")
    app.state.mock = state
    management = APIRouter(prefix="/api/management")

    @app.middleware("http")
    async def record_and_check_key(request: Request, call_next):
        state.requests.append((request.method, request.url.path, dict(request.headers)))
        if api_key and request.url.path.startswith("/api/management"):
            if not secrets.compare_digest(request.headers.get("x-api-key", "").encode(), api_key.encode()):
                return Response(status_code=401)
        return await call_next(request)

    async def body_of(request: Request, kind: str) -> dict:
        try:
            body = await request.json()
            ok = body["@type"] == kind and body["@context"]["@vocab"] == VOCAB
        except (ValueError, KeyError, TypeError):
            ok = False
        if not ok:
            raise HTTPException(400, f"expected a {kind} with the EDC @vocab")
        return body

    def page_of(items: list[dict], body: dict) -> list[dict]:
        offset, limit = int(body.get("offset", 0)), int(body.get("limit", 50))
        return [_jsonld(item, offset + i) for i, item in enumerate(items[offset : offset + limit], start=0)]

    @management.post(paths["negotiations"])
    async def negotiations(request: Request):
        body = await body_of(request, "QuerySpec")
        items = [{"@id": "syn-negotiation-failed", "@type": "ContractNegotiation", "state": "TERMINATED"}]
        for agreement_id, dataset_id in state.agreements.items():
            items.append({
                "@id": f"neg-{agreement_id}", "@type": "ContractNegotiation", "state": "FINALIZED",
                "contractAgreementId": agreement_id, "counterPartyAddress": state.provider(dataset_id),
            })
        return page_of(items, body)

    @management.post(paths["agreements"])
    async def agreements(request: Request):
        body = await body_of(request, "QuerySpec")
        items = [
            {"@id": agreement_id, "@type": "ContractAgreement", "assetId": state.datasets[dataset_id].asset_id,
             "contractSigningDate": 1_750_000_000 + i}
            for i, (agreement_id, dataset_id) in enumerate(state.agreements.items())
        ]
        return page_of(items, body)

    @management.post(paths["transfers"])
    async def start_transfer(request: Request):
        body = await body_of(request, "TransferRequest")
        dataset_id = state.agreements.get(body.get("contractId"))
        if (
            dataset_id is None
            or body.get("counterPartyAddress") != state.provider(dataset_id)
            or not body.get("protocol")
            or not body.get("transferType")
        ):
            raise HTTPException(400, "unknown agreement or incomplete transfer request")
        transfer_id = f"syn-transfer-{state.number()}"
        state.transfers[transfer_id] = {"dataset": dataset_id, "polls": 0, "request": body}
        return _jsonld({"@type": "IdResponse", "@id": transfer_id, "createdAt": 0}, 0)

    def transfer_or_404(transfer_id: str) -> dict:
        if transfer_id not in state.transfers:
            raise HTTPException(404, "unknown transfer")
        return state.transfers[transfer_id]

    def started(transfer: dict) -> bool:
        blocked = state.terminated | state.never_starts
        return transfer["dataset"] not in blocked and transfer["polls"] > state.polls_before_started

    @management.get(paths["state"])
    def transfer_state(id: str):
        transfer = transfer_or_404(id)
        transfer["polls"] += 1
        if transfer["dataset"] in state.terminated:
            value = "TERMINATED"
        else:
            value = "STARTED" if started(transfer) else "REQUESTED"
        return _jsonld({"@type": "TransferState", "state": value}, transfer["polls"])

    @management.get(paths["dataaddress"])
    def data_address(id: str, request: Request):
        transfer = transfer_or_404(id)
        if not started(transfer) or state.dataaddress_404s > 0:
            state.dataaddress_404s = max(0, state.dataaddress_404s - 1)
            raise HTTPException(404, "no data address yet")
        dataset = state.datasets[transfer["dataset"]]
        token = f"syn-token-{secrets.token_hex(16)}"
        state.tokens[token] = dataset.id
        endpoint = str(request.base_url).rstrip("/") + "/public"
        if dataset.id not in SHARED_ENDPOINT:
            endpoint += f"/{dataset.asset_id}"
        return _jsonld({"@type": "DataAddress", "endpoint": endpoint, "authorization": token}, state.number())

    app.include_router(management)

    def all_rows(dataset_id: str) -> list[dict]:
        minute = clock().replace(second=0, microsecond=0)
        if (dataset_id, minute) not in cache:
            cache.clear()
            cache[dataset_id, minute] = datasets.rows(dataset_id, minute)
        return cache[dataset_id, minute]

    def filtered(dataset: Dataset, rows: list[dict], query) -> list[dict]:
        for logical, parameter in dataset.filters.items():
            value, name = query.get(parameter), FILTER_FIELDS.get(logical)
            if not value or not name:
                continue
            try:
                if logical == "start_year":
                    rows = [r for r in rows if r[name] >= int(value)]
                elif logical == "end_year":
                    rows = [r for r in rows if r[name] <= int(value)]
                elif logical == "start_date":
                    rows = [r for r in rows if r[name][:10] >= date.fromisoformat(value).isoformat()]
                elif logical == "end_date":
                    end = (date.fromisoformat(value) + timedelta(days=1)).isoformat()
                    rows = [r for r in rows if r[name][:10] < end]
                else:
                    rows = [r for r in rows if r[name] == value]
            except ValueError:
                raise HTTPException(400, f"bad value for {parameter}") from None
        return rows

    def paged(dataset: Dataset, rows: list[dict], request: Request, paging: dict | None = None) -> Response:
        paging = paging or dataset.paging
        style, query = paging["style"], request.query_params
        body, content_type = None, "application/json"

        def number(name: str, default: int) -> int:
            try:
                return max(0, int(query.get(name, default)))
            except ValueError:
                raise HTTPException(400, f"bad value for {name}") from None

        default_size = DEFAULT_PAGE_SIZE[style]
        if style == "offset" and paging.get("items_field") == "data":  # {"data": [...], "meta": {...}}
            start = number(paging.get("offset_param", "offset"), 0)
            size = min(200, number(paging.get("limit_param", "limit"), default_size))
            chunk = rows[start : start + size]
            meta = {"total": len(rows), "limit": size, "offset": start, "returned": len(chunk),
                    "coverage": datasets.coverage(rows)}
            return Response(json.dumps({"data": chunk, "meta": meta}, ensure_ascii=False),
                            headers={"content-type": "application/json", TEST_DATA_HEADER: "true"})
        if style == "page":
            first = paging.get("first_page", 1)
            page = number(paging.get("page_param", "page"), first)
            size = number(paging.get("size_param", "size"), default_size)
            start = max(0, page - first) * size
            chunk = rows[start : start + size]
        elif style == "offset":
            start = number(paging.get("offset_param", "offset"), 0)
            size = number(paging.get("limit_param", "limit"), default_size)
            chunk = rows[start : start + size]
        else:
            start = number("cursor", 0)
            chunk = rows[start : start + default_size]
        body, content_type = datasets.render(dataset.id, chunk)
        if style == "next":
            document = json.loads(body)
            more = start + default_size < len(rows)
            url = request.url.include_query_params(cursor=start + default_size)
            document[paging.get("next_field", "next")] = str(url) if more else None
            body = json.dumps(document, ensure_ascii=False).encode()
        return Response(body, headers={"content-type": content_type, TEST_DATA_HEADER: "true"})

    def tail_pages(dataset: Dataset, request: Request) -> Response:
        """offset and limit only: anything else is refused, as the real endpoint does."""
        query = request.query_params
        if set(query) - {"offset", "limit"}:
            raise HTTPException(400, "unknown query parameter")
        try:
            offset, limit = max(0, int(query.get("offset", 0))), min(1000, max(1, int(query.get("limit", 1000))))
        except ValueError:
            raise HTTPException(400, "bad offset or limit") from None
        rows = all_rows(dataset.id)
        body = {"data": rows[offset:offset + limit], "meta": datasets.soil_meta(rows, len(rows), offset, limit)}
        return Response(json.dumps(body, ensure_ascii=False),
                        headers={"content-type": "application/json", TEST_DATA_HEADER: "true"})

    @app.get("/public")
    @app.get("/public/{rest:path}")
    def data_plane(request: Request, rest: str = ""):
        header = request.headers.get("authorization", "")
        dataset_id = state.tokens.get(header.removeprefix("Bearer "))
        if dataset_id is None:
            raise HTTPException(401, "missing, unknown or expired token")
        dataset = state.datasets[dataset_id]
        # A token never opens another dataset's own address.
        other = state.registry.by_asset(rest.split("/")[0])
        if other is not None and other.id != dataset_id:
            raise HTTPException(403, "this token is for another dataset")
        if dataset_id in state.broken_data:
            raise HTTPException(500, "dataset broken")
        if dataset.lookup:
            return looked_up(dataset, request)
        if dataset.paging and dataset.paging["style"] == "probe":
            return numbered_pages(dataset, request)
        if dataset.paging and dataset.paging["style"] == "tail":
            return tail_pages(dataset, request)
        if dataset.paging and dataset.paging["style"] == "page-total":
            return enveloped(dataset, dataset.paging, dataset.filters, request)
        rows = filtered(dataset, all_rows(dataset_id), request.query_params)
        if dataset.paging:
            return paged(dataset, rows, request)
        body, content_type = datasets.render(dataset_id, rows)
        return Response(body, headers={"content-type": content_type, TEST_DATA_HEADER: "true"})

    @app.get("/direct/{asset_id}")
    def direct_data(asset_id: str, request: Request):
        """The Portal style: the bare token."""
        dataset = state.registry.by_asset(asset_id)
        header = request.headers.get("authorization", "")
        expected = state.portal_tokens.get(dataset.id) if dataset else None
        if expected is None or not secrets.compare_digest(header.encode(), expected.encode()):
            raise HTTPException(401, "missing, unknown or expired token")
        if dataset.id in state.broken_data:
            raise HTTPException(500, "dataset broken")
        if dataset.lookup:
            return looked_up(dataset, request)
        if dataset.direct_paging and dataset.direct_paging["style"] == "tail":
            return tail_pages(dataset, request)
        if dataset.direct_paging is None:  # a plain list: query parameters are ignored
            body, content_type = datasets.render(dataset.id, all_rows(dataset.id))
            return Response(body, headers={"content-type": content_type, TEST_DATA_HEADER: "true"})
        if dataset.direct_paging["style"] == "probe":
            return numbered_pages(dataset, request)
        if dataset.direct_paging["style"] == "offset":
            rows = filtered(dataset, all_rows(dataset.id), request.query_params)
            return paged(dataset, rows, request, dataset.direct_paging)
        return enveloped(dataset, dataset.direct_paging, dataset.direct_filters, request)

    def numbered_pages(dataset: Dataset, request: Request) -> Response:
        """Only ?page=N; each later page repeats the row before it; past the end, HTTP 500."""
        try:
            page = max(1, int(request.query_params.get("page", 1)))
        except ValueError:
            page = 1
        rows, size = all_rows(dataset.id), dataset.paging["size"]
        step = size - 1
        start = (page - 1) * step
        past_end = start + 1 >= len(rows)  # as the real data plane answers it: HTTP 500
        document = {"errors": ["Received code transferring HTTP data: 400 - Bad Request."]} if past_end \
            else rows[start : start + size]
        return Response(json.dumps(document), 500 if past_end else 200,
                        headers={"content-type": "application/json", TEST_DATA_HEADER: "true"})

    def looked_up(dataset: Dataset, request: Request) -> Response:
        """A GeoJSON geometry [lon, lat], or null for an unknown id."""
        wanted = request.query_params.get(dataset.lookup.get("param", "id"))
        row = next((r for r in all_rows(dataset.id) if str(r["entity_id"]) == wanted), None)
        document = row and row["geometry"]
        return Response(json.dumps(document), headers={"content-type": "application/json", TEST_DATA_HEADER: "true"})

    def enveloped(dataset: Dataset, paging: dict, filters: dict, request: Request) -> Response:
        """page/pageSize/total/items, oldest first, fromTime/toTime."""
        query = request.query_params
        rows = filtered(dataset, all_rows(dataset.id), query)
        zone = ZoneInfo(dataset.timezone)
        for logical, keep in (("from_time", lambda a, b: a >= b), ("to_time", lambda a, b: a <= b)):
            value = query.get(filters.get(logical, ""))
            if not value:
                continue
            limit = parse.parse_time(value, zone)
            if limit is None:
                raise HTTPException(400, f"bad value for {logical}")
            rows = [r for r in rows if (moment := _row_time(r, zone)) is None or keep(moment, limit)]
        try:
            page = max(1, int(query.get(paging.get("page_param", "page"), 1)))
            size = max(1, int(query.get(paging.get("size_param", "pageSize"), 50)))
        except ValueError:
            raise HTTPException(400, "bad page or page size") from None
        document = {"page": page, "pageSize": size, "total": len(rows), "items": rows[(page - 1) * size : page * size]}
        return Response(json.dumps(document, ensure_ascii=False),
                        headers={"content-type": "application/json", TEST_DATA_HEADER: "true"})

    return app


def _row_time(row: dict, zone: ZoneInfo) -> datetime | None:
    for name in ("time", "stamp", "timestamp"):
        if isinstance(row.get(name), str):
            return parse.parse_time(row[name], zone)
    return None


app = create_app()
