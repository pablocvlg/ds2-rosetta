"""DS2 Connector client: EDC management API v3 and data plane (docs/PLAN.md section 5).

No token or key is ever logged: the call log holds the dataset id, method, path
(without query string), status and duration, and error messages are built from
method, path and status only.
"""

import json
import logging
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qsl, quote, urlencode, urljoin, urlsplit, urlunsplit

import httpx

from rosetta.catalog.registry import Dataset
from rosetta.config import Settings
from rosetta.connector import direct
from rosetta.ingest import parse

# httpx logs full URLs at INFO level, query strings included.
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger(__name__)

VOCAB = "https://w3id.org/edc/v0.0.1/ns/"
CONTEXT = {"@vocab": VOCAB}
TEST_DATA_HEADER = "X-Rosetta-Test-Data"
HTTP_TIMEOUT = 30.0
QUERY_LIMIT = 200
MAX_QUERY_PAGES = 50
DEFAULT_MAX_PAGES = 50
TOKEN_EXPIRED = "token expired: fetch a new one in the Portal"


class ConnectorError(Exception):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class NoAccess(ConnectorError):
    """Nothing is set up to reach the dataset: no token or endpoint, and no management URL."""


@dataclass(frozen=True)
class Agreement:
    agreement_id: str
    asset_id: str
    provider: str


@dataclass(frozen=True)
class Edr:
    endpoint: str
    token: str = field(repr=False)
    transfer_id: str = ""
    agreement_id: str = ""


@dataclass
class Provenance:
    dataset_id: str
    asset_id: str
    agreement_id: str | None
    transfer_id: str | None
    fetched_at: datetime
    rows: int = 0
    pages: int = 0
    source: str = "connector"  # connector, synthetic or snapshot
    test_data: bool = False
    truncated: bool = False
    notes: list[str] = field(default_factory=list)
    meta: dict | None = None  # the source's own summary of the data, from the first page
    data_end: str | None = None  # the newest record's date, when the recent window was empty


@dataclass
class Pull:
    records: list[dict]
    provenance: Provenance


def get_value(item: dict, name: str):
    """Reads a JSON-LD key: plain, edc: prefixed or full IRI; unwraps the value."""
    if not isinstance(item, dict):
        return None
    for key in (name, f"edc:{name}", VOCAB + name):
        if key in item:
            value = item[key]
            while True:
                if isinstance(value, list):
                    value = value[0] if value else None
                elif isinstance(value, dict) and "@value" in value:
                    value = value["@value"]
                else:
                    return value
    return None


def _with_query(url: str, params: dict) -> str:
    """Adds parameters, keeping the URL exactly as it was when there are none."""
    if not params:
        return url
    parts = urlsplit(url)
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k not in params]
    return urlunsplit(parts._replace(query=urlencode(query + list(params.items()))))


def _origin(url: str) -> tuple[str, str]:
    parts = urlsplit(url)
    return parts.scheme.lower(), parts.netloc.lower()


class Connector:
    def __init__(
        self,
        settings: Settings,
        http=None,
        sleep: Callable[[float], None] | None = None,
        clock: Callable[[], float] | None = None,
        today: Callable[[], datetime] | None = None,
    ):
        self.settings = settings
        self.http = http or httpx.Client(timeout=HTTP_TIMEOUT, verify=settings.edc_verify_tls)
        self._sleep = sleep or (lambda seconds: time.sleep(seconds))
        self._clock = clock or time.monotonic
        self._today = today or (lambda: datetime.now(UTC))
        self.calls: deque[dict] = deque(maxlen=500)
        self._agreements: dict[str, Agreement] | None = None
        self._edrs: dict[str, Edr] = {}

    # --- HTTP ------------------------------------------------------------

    def _send(self, method: str, url: str, headers: dict, body: dict | None = None, dataset: str | None = None):
        """`dataset` is the id the call is made for, so that the log can name it.

        It is passed down rather than stored: several pulls share one client.
        """
        path = "?"
        started = self._clock()
        status = None
        try:
            path = urlsplit(url).path or "/"
            options = {} if body is None else {"json": body}
            response = self.http.request(method, url, headers=headers, **options)
            status = response.status_code
            return response
        except Exception as error:
            # Only the type: an exception's text could quote headers or URLs.
            raise ConnectorError(f"{method} {path}: {type(error).__name__}") from None
        finally:
            self.calls.append({
                "time": datetime.now(UTC).isoformat(timespec="seconds"), "dataset": dataset,
                "method": method, "path": path,
                "status": status, "duration_ms": round((self._clock() - started) * 1000),
            })

    def _management(self, method: str, path: str, body: dict | None = None, dataset: str | None = None):
        base = self.settings.edc_management_url
        if not base:
            raise NoAccess("ROSETTA_EDC_MANAGEMENT_URL is not set")
        headers = {"Accept": "application/json"}
        if self.settings.edc_api_key:
            headers[self.settings.edc_api_key_header] = self.settings.edc_api_key
        response = self._send(method, base + path, headers, body, dataset)
        if not 200 <= response.status_code < 300:
            raise ConnectorError(f"{method} {path}: HTTP {response.status_code}", response.status_code)
        try:
            return response.json()
        except ValueError:
            raise ConnectorError(f"{method} {path}: the answer is not JSON") from None

    # --- Agreements ------------------------------------------------------

    def _query_all(self, path: str, dataset: str | None = None) -> list[dict]:
        items, previous, offset = [], None, 0
        for _ in range(MAX_QUERY_PAGES):
            query = {"@context": CONTEXT, "@type": "QuerySpec", "offset": offset, "limit": QUERY_LIMIT}
            page = self._management("POST", path, query, dataset)
            if not isinstance(page, list):
                raise ConnectorError(f"POST {path}: expected a list")
            if not page or page == previous:
                break
            items += page
            previous, offset = page, offset + len(page)
        return items

    def agreements(self, refresh: bool = False, dataset: str | None = None) -> dict[str, Agreement]:
        """The newest usable agreement for each asset id.

        The two queries cover every asset; `dataset` is the pull that needed them.
        """
        if self._agreements is not None and not refresh:
            return self._agreements
        providers = {}
        for negotiation in self._query_all(self.settings.edc_negotiations_path, dataset):
            agreement_id = get_value(negotiation, "contractAgreementId")
            address = get_value(negotiation, "counterPartyAddress")
            if agreement_id and address:
                providers[agreement_id] = address
        found: dict[str, tuple[float, Agreement]] = {}
        for item in self._query_all(self.settings.edc_agreements_path, dataset):
            agreement_id, asset_id = get_value(item, "@id"), get_value(item, "assetId")
            if not asset_id or agreement_id not in providers:
                continue
            try:
                signed = float(get_value(item, "contractSigningDate") or 0)
            except (TypeError, ValueError):
                signed = 0.0
            if asset_id not in found or signed >= found[asset_id][0]:
                found[asset_id] = (signed, Agreement(agreement_id, asset_id, providers[agreement_id]))
        self._agreements = {asset_id: agreement for asset_id, (_, agreement) in found.items()}
        return self._agreements

    # --- Transfer and EDR ------------------------------------------------

    def _wait(self, deadline: float, what: str) -> None:
        if self._clock() >= deadline:
            raise ConnectorError(f"{what}: gave up after {self.settings.edc_poll_timeout:g} s")
        self._sleep(self.settings.edc_poll_interval)

    def _new_edr(self, asset_id: str, dataset: str) -> Edr:
        agreement = self.agreements(dataset=dataset).get(asset_id)
        if agreement is None:
            agreement = self.agreements(refresh=True, dataset=dataset).get(asset_id)
        if agreement is None:
            raise ConnectorError(f"no agreement for asset {asset_id!r}")
        try:
            response = self._management("POST", self.settings.edc_transfers_path, {
                "@context": CONTEXT,
                "@type": "TransferRequest",
                "counterPartyAddress": agreement.provider,
                "contractId": agreement.agreement_id,
                "protocol": self.settings.edc_protocol,
                "transferType": self.settings.edc_transfer_type,
            }, dataset)
        except ConnectorError:
            self._agreements = None  # it may have been replaced: look again next time
            raise
        transfer_id = get_value(response, "@id")
        if not transfer_id:
            raise ConnectorError("the transfer response has no @id")
        quoted = quote(str(transfer_id), safe="")
        deadline = self._clock() + self.settings.edc_poll_timeout

        state_path = self.settings.edc_state_path.replace("{id}", quoted)
        while True:
            state = get_value(self._management("GET", state_path, dataset=dataset), "state")
            if state == "STARTED":
                break
            if state in ("TERMINATED", "TERMINATING"):
                raise ConnectorError(f"transfer for asset {asset_id!r} was terminated")
            self._wait(deadline, f"transfer for asset {asset_id!r} not started")

        address_path = self.settings.edc_dataaddress_path.replace("{id}", quoted)
        while True:
            try:
                address = self._management("GET", address_path, dataset=dataset)
                break
            except ConnectorError as error:
                if error.status != 404:  # the EDR can lag just behind STARTED
                    raise
                self._wait(deadline, f"no data address for asset {asset_id!r}")
        endpoint, token = get_value(address, "endpoint"), get_value(address, "authorization")
        if not endpoint or not token:
            raise ConnectorError("the data address has no endpoint or authorization")
        return Edr(str(endpoint), str(token), str(transfer_id), agreement.agreement_id)

    def _edr(self, asset_id: str, dataset: str) -> Edr:
        if asset_id not in self._edrs:
            self._edrs[asset_id] = self._new_edr(asset_id, dataset)
        return self._edrs[asset_id]

    # --- Direct mode -----------------------------------------------------

    def direct_entry(self, dataset_id: str) -> "direct.DirectEntry | None":
        """Read on every pull, so that a new token needs no restart."""
        try:
            entry = direct.load(self.settings.edr_file, self.settings.edrs_json).get(dataset_id)
        except direct.EdrFileError as error:
            raise ConnectorError(str(error)) from None
        if entry is not None:
            problem = direct.check(entry.endpoint, entry.token)
            if problem:
                raise ConnectorError(f"direct entry: {problem}")
        return entry

    def _get_direct(self, dataset: Dataset, url_for: Callable[[Edr], str], edr: Edr):
        """The token exactly as given, no prefix, and no retry: only the Portal can renew it."""
        url = url_for(edr)
        response = self._send("GET", url, {"Authorization": edr.token}, dataset=dataset.id)
        if response.status_code in (401, 403):
            raise ConnectorError(TOKEN_EXPIRED, response.status_code)
        if not 200 <= response.status_code < 300:
            raise ConnectorError(f"GET {urlsplit(url).path}: HTTP {response.status_code}", response.status_code)
        return response, url, edr

    # --- Data ------------------------------------------------------------

    def _get_data(self, dataset: Dataset, url_for: Callable[[Edr], str]):
        """(response, url, edr). A 401 or 403 gets one new transfer and one retry."""
        asset_id = dataset.asset_id
        for attempt in (1, 2):
            edr = self._edr(asset_id, dataset.id)
            url = url_for(edr)
            headers = {"Authorization": f"{self.settings.edc_auth_prefix}{edr.token}"}
            response = self._send("GET", url, headers, dataset=dataset.id)
            if response.status_code in (401, 403) and attempt == 1:
                self._edrs.pop(asset_id, None)
                continue
            if not 200 <= response.status_code < 300:
                self._edrs.pop(asset_id, None)
                raise ConnectorError(
                    f"GET {urlsplit(url).path}: HTTP {response.status_code}", response.status_code
                )
            return response, url, edr

    def _fetch(self, dataset: Dataset, by_hand: Edr | None, path: str, query: dict):
        """One data request, in direct or management mode."""
        def url_for(edr: Edr) -> str:
            url = edr.endpoint
            if path:
                parts = urlsplit(url)
                url = urlunsplit(parts._replace(path=parts.path.rstrip("/") + "/" + path.lstrip("/")))
            return _with_query(url, query)

        if by_hand:
            return self._get_direct(dataset, url_for, by_hand)
        return self._get_data(dataset, url_for)

    def _pull_window(self, dataset: Dataset, by_hand: Edr | None, path: str, params: dict, from_name: str) -> Pull:
        """The recent rows of a page/total endpoint that lists the oldest rows first.

        If the window holds more than max_pages, its newest pages are taken. If it is
        empty, the newest pages of the whole dataset are taken instead.
        """
        paging = (dataset.direct_paging if by_hand else dataset.paging) or {}
        if paging.get("style") != "page-total":
            raise ConnectorError("a window needs paging style page-total")
        size = paging.get("size") or 200
        first = paging.get("first_page", 1)
        provenance = Provenance(dataset.id, dataset.asset_id, None, None, self._today())
        since = (self._today() - timedelta(days=dataset.window.get("days", 7))).astimezone(UTC)

        def page(number: int, extra: dict) -> tuple[list, int]:
            query = {**params, **extra, paging.get("page_param", "page"): str(number),
                     paging.get("size_param", "pageSize"): str(size)}
            response, url, edr = self._fetch(dataset, by_hand, path, query)
            kind, document = parse.load_document(response.content, response.headers.get("content-type", ""))
            items = total = None
            if isinstance(document, dict):
                items = document.get(paging.get("items_field", "items"))
                total = document.get(paging.get("total_field", "total"))
            if not isinstance(items, list) or not isinstance(total, int):
                raise ConnectorError(f"GET {urlsplit(url).path}: expected a list of items and a total")
            provenance.agreement_id, provenance.transfer_id = edr.agreement_id or None, edr.transfer_id or None
            if response.headers.get(TEST_DATA_HEADER, "").lower() == "true":
                provenance.test_data = True
            return parse.records_from("json", items, dataset.timezone, parse.time_fields(dataset.roles)), total

        window = {from_name: since.strftime("%Y-%m-%dT%H:%M:%SZ")}
        head, total = page(first, window)
        latest = not head and not total
        limit = paging.get("max_pages", DEFAULT_MAX_PAGES)
        if latest:
            window, limit = {}, dataset.window.get("latest_pages", limit)
            head, total = page(first, window)
        records: list[dict] = []
        if head:
            per_page = len(head) if len(head) < min(size, total) else size  # the server may cap the size
            last = first + max(0, total - 1) // per_page
            start = max(first, last - limit + 1)
            previous = None
            for number in range(start, last + 1):
                rows = head if number == first else page(number, window)[0]
                if not rows or rows == previous:
                    provenance.truncated = True
                    provenance.notes.append("the pages ended early or repeated")
                    break
                records += rows
                previous = rows
                provenance.pages += 1
            if start > first and not latest:
                provenance.truncated = True
                provenance.notes.append(f"only the newest {limit} pages of the period were fetched")
        if latest and records:
            times = [r["time"] for r in records if isinstance(r.get("time"), datetime)]
            if times:
                provenance.data_end = max(times).date().isoformat()
                provenance.notes.append(
                    f"no records in the last {dataset.window.get('days', 7)} days: these are the newest, "
                    f"and the data ends on {provenance.data_end}")
        for note in provenance.notes:
            log.warning("%s: %s", dataset.id, note)
        provenance.rows = len(records)
        provenance.fetched_at = datetime.now(UTC)
        return Pull(records, provenance)

    def _pull_newest(self, dataset: Dataset, by_hand: Edr | None, path: str, params: dict) -> Pull:
        """The newest days of an endpoint with only ?page=N, no total, oldest rows first.

        A page past the end answers a 4xx or 5xx status or a body that is not a list (the
        real data plane sends 500 with {"errors": [...]}). Only page 1 failing is a failure.
        The last page is found by doubling,
        then bisecting, and remembered for the day.
        """
        paging = (dataset.direct_paging if by_hand else dataset.paging) or {}
        first = paging.get("first_page", 1)
        provenance = Provenance(dataset.id, dataset.asset_id, None, None, self._today())
        pages: dict[int, list | None] = {}

        def page(number: int, probing: bool = True) -> list | None:
            """None means past the end; when not probing, a failure is raised."""
            if number in pages:
                return pages[number]
            held = self._edrs.get(dataset.asset_id)
            try:
                response, url, edr = self._fetch(
                    dataset, by_hand, path, {**params, paging.get("page_param", "page"): str(number)})
            except ConnectorError as error:
                # No status is a network failure; 401 and 403 are the token, not the end.
                past_end = (error.status or 0) >= 400 and error.status not in (401, 403)
                if number == first or not probing or not past_end:
                    raise
                if held and not by_hand:  # the transfer is fine: do not start another
                    self._edrs[dataset.asset_id] = held
                pages[number] = None
                return None
            try:
                kind, document = parse.load_document(response.content, response.headers.get("content-type", ""))
            except ValueError:
                kind, document = None, None
            if not isinstance(document, list):
                if probing and number != first:
                    pages[number] = None
                    return None
                raise ConnectorError(f"GET {urlsplit(url).path}: expected a list of rows")
            provenance.agreement_id, provenance.transfer_id = edr.agreement_id or None, edr.transfer_id or None
            if response.headers.get(TEST_DATA_HEADER, "").lower() == "true":
                provenance.test_data = True
            rows = parse.records_from("json", document, dataset.timezone, parse.time_fields(dataset.roles))
            pages[number] = rows if document else None
            return pages[number]

        cache = self.settings.data_dir / "lookup" / f"{dataset.id}.pages.json"
        today = self._today().date().isoformat()
        last = None
        try:
            saved = json.loads(cache.read_text(encoding="utf-8"))
            if saved["date"] == today and page(saved["last"]):
                last = saved["last"]
        except (OSError, ValueError, KeyError, TypeError):
            pass
        if last is None:
            if page(first) is None:
                raise ConnectorError("the first page holds no rows")
            low, step = first, 1
            while page(low + step) is not None:
                low, step = low + step, step * 2
                if step > 1_000_000:
                    raise ConnectorError("no last page found")
            high = low + step
            while high - low > 1:
                middle = (low + high) // 2
                low, high = (middle, high) if page(middle) is not None else (low, middle)
            last = low
        else:  # it may have grown since this morning
            while page(last + 1) is not None:
                last += 1
        try:
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps({"date": today, "last": last}), encoding="utf-8")
        except OSError as error:
            log.warning("%s: last page not remembered (%s)", dataset.id, type(error).__name__)

        name = parse.time_fields(dataset.roles)[0]

        def days(rows):
            return [r[name].date() for r in rows if isinstance(r.get(name), datetime)]

        newest = max(days(page(last)), default=None)
        if newest is None:
            raise ConnectorError(f"the rows have no {name}")
        since = newest - timedelta(days=dataset.window.get("days", 31) - 1)
        records: list[dict] = []
        number = last
        while number >= first:
            rows = page(number, probing=False) or []
            records = rows + records
            provenance.pages += 1
            if min(days(rows), default=since) < since:
                break
            number -= 1
        records = [r for r in records if isinstance(r.get(name), datetime) and r[name].date() >= since]
        records, provenance.meta = parse.drop_sentinels(records, dataset.roles)
        provenance.data_end = newest.isoformat()
        provenance.rows = len(records)
        provenance.fetched_at = datetime.now(UTC)
        return Pull(records, provenance)

    def _pull_tail(self, dataset: Dataset, by_hand: Edr | None, path: str, paging: dict) -> Pull:
        """The newest `window.hours` of an offset/limit endpoint that lists the oldest rows first.

        Only offset and limit are sent: the endpoint refuses any other parameter. The first
        answer's meta gives the total and the period, so the rows those hours take can be
        estimated; one page more is read, and the rows are then cut by their time.
        """
        size = paging.get("size") or 1000
        hours = dataset.window.get("hours")  # None: all of the default window
        items_field = paging.get("items_field", "data")
        provenance = Provenance(dataset.id, dataset.asset_id, None, None, datetime.now(UTC))

        def page(offset: int) -> tuple[list, dict]:
            query = {paging.get("offset_param", "offset"): str(offset), paging.get("limit_param", "limit"): str(size)}
            response, url, edr = self._fetch(dataset, by_hand, path, query)
            _, document = parse.load_document(response.content, response.headers.get("content-type", ""))
            items = document.get(items_field) if isinstance(document, dict) else None
            meta = document.get("meta") if isinstance(document, dict) else None
            if not isinstance(items, list) or not isinstance(meta, dict):
                raise ConnectorError(f"GET {urlsplit(url).path}: expected {items_field} and meta")
            provenance.agreement_id, provenance.transfer_id = edr.agreement_id or None, edr.transfer_id or None
            if response.headers.get(TEST_DATA_HEADER, "").lower() == "true":
                provenance.test_data = True
            return parse.records_from("json", items, dataset.timezone, parse.time_fields(dataset.roles)), meta

        head, meta = page(0)
        total = meta.get(paging.get("total_field", "total"))
        if not isinstance(total, int):
            raise ConnectorError("the answer's meta has no total")
        offset = parse.tail_offset(meta, total, hours, size) if hours else 0
        limit = paging.get("max_pages", DEFAULT_MAX_PAGES)
        if total - offset > limit * size:
            offset = total - limit * size
            provenance.truncated = True
            provenance.notes.append(f"only the newest {limit} pages were fetched")
        records: list[dict] = []
        while offset < total:
            rows = head if offset == 0 else page(offset)[0]
            if not rows:
                provenance.truncated = True
                provenance.notes.append("the pages ended before the stated total")
                break
            records += rows
            offset += len(rows)
            provenance.pages += 1
        provenance.meta = meta
        if hours:
            records = parse.newest_hours(records, dataset.roles, hours)
        records = parse.spread(records, dataset.roles)
        provenance.rows = len(records)
        provenance.fetched_at = datetime.now(UTC)
        return Pull(records, provenance)

    def lookup(self, dataset: Dataset, value: str):
        """One lookup call: (the JSON answer, which may be None, and whether it is test data)."""
        entry = self.direct_entry(dataset.id)
        by_hand = Edr(entry.endpoint, entry.token) if entry else None
        path = dataset.direct_path if entry else dataset.path
        response, url, edr = self._fetch(dataset, by_hand, path, {dataset.lookup.get("param", "id"): value})
        try:
            document = response.json()
        except ValueError:
            raise ConnectorError(f"GET {urlsplit(url).path}: the answer is not JSON") from None
        return document, response.headers.get(TEST_DATA_HEADER, "").lower() == "true", edr

    def pull(self, dataset: Dataset, filters: dict | None = None) -> Pull:
        """All records of a dataset. `filters` uses the registry's filter names."""
        entry = self.direct_entry(dataset.id)
        by_hand = Edr(entry.endpoint, entry.token) if entry else None
        names = dataset.direct_filters if entry else dataset.filters
        path = dataset.direct_path if entry else dataset.path
        params = {k: str(v) for k, v in (dataset.direct_query if entry else dataset.query).items()}
        for name, value in (filters or {}).items():
            if name not in names:
                raise ValueError(f"{dataset.id} has no filter {name!r}")
            params[names[name]] = str(value)

        chosen = (dataset.direct_paging if entry else dataset.paging) or {}
        if chosen.get("style") == "probe":
            return self._pull_newest(dataset, by_hand, path, params)
        if chosen.get("style") == "tail":
            return self._pull_tail(dataset, by_hand, path, chosen)

        if dataset.window and not filters and "from_time" in names and names["from_time"] not in params:
            return self._pull_window(dataset, by_hand, path, params, names["from_time"])

        paging = (dataset.direct_paging if entry else dataset.paging) or {}
        style = paging.get("style")
        max_pages = paging.get("max_pages", DEFAULT_MAX_PAGES) if style else 1
        size = paging.get("size")
        records: list[dict] = []
        provenance = Provenance(dataset.id, dataset.asset_id, None, None, datetime.now(UTC))
        previous, next_url, visited = None, None, set()

        def url_for(edr: Edr) -> str:
            if next_url:
                return next_url
            url = edr.endpoint
            if path:
                parts = urlsplit(url)
                url = urlunsplit(parts._replace(path=parts.path.rstrip("/") + "/" + path.lstrip("/")))
            query = dict(params)
            if style == "page":
                query[paging.get("page_param", "page")] = str(paging.get("first_page", 1) + provenance.pages)
                if size:
                    query[paging.get("size_param", "size")] = str(size)
            elif style == "offset":
                query[paging.get("offset_param", "offset")] = str(len(records))
                if size:
                    query[paging.get("limit_param", "limit")] = str(size)
            elif style == "page-total":
                query[paging.get("page_param", "page")] = str(paging.get("first_page", 1) + provenance.pages)
                if size:
                    query[paging.get("size_param", "pageSize")] = str(size)
            elif style == "next" and size:
                query[paging.get("size_param", "size")] = str(size)
            return _with_query(url, query)

        def truncate(reason: str) -> None:
            provenance.truncated = True
            provenance.notes.append(reason)
            log.warning("%s: %s", dataset.id, reason)

        while True:
            if by_hand:
                response, url, edr = self._get_direct(dataset, url_for, by_hand)
            else:
                response, url, edr = self._get_data(dataset, url_for)
            visited.add(url)
            kind, document = parse.load_document(response.content, response.headers.get("content-type", ""))
            total, enveloped = None, False
            if style == "page-total" and isinstance(document, dict):
                items = document.get(paging.get("items_field", "items"))
                if isinstance(items, list):
                    kind, document, enveloped = "json", items, True
                    total = response.json().get(paging.get("total_field", "total"))
                    total = total if isinstance(total, int) else None
            named = paging.get("items_field")
            if style == "offset" and named:
                items = document.get(named) if isinstance(document, dict) else None
                if not isinstance(items, list):
                    raise ConnectorError(f"GET {urlsplit(url).path}: the answer has no list of {named}")
                meta = document.get("meta")
                if isinstance(meta, dict):
                    provenance.meta = provenance.meta or meta
                    total = meta.get(paging.get("total_field", "total"))
                    total = total if isinstance(total, int) else None
                kind, document = "json", items
            if style == "page-total" and not enveloped and provenance.pages:
                raise ConnectorError(f"GET {urlsplit(url).path}: a later page has no list of items")
            page = parse.records_from(kind, document, dataset.timezone, parse.time_fields(dataset.roles))
            if style in ("page", "offset") or enveloped:
                if not page:
                    if total is not None and len(records) < total:
                        truncate("the pages ended before the stated total")
                    break
                if page == previous:
                    truncate("a page was repeated: the paging parameters may be ignored")
                    break
                # One request past the limit only checks whether more data exists.
                if provenance.pages >= max_pages:
                    truncate(f"stopped at the limit of {max_pages} pages")
                    break
            records += page
            previous = page
            provenance.pages += 1
            provenance.agreement_id, provenance.transfer_id = edr.agreement_id or None, edr.transfer_id or None
            if response.headers.get(TEST_DATA_HEADER, "").lower() == "true":
                provenance.test_data = True
            if style is None:
                break
            if style == "offset" and total is not None and len(records) >= total:
                break
            if style == "page-total":
                if not enveloped:  # not the expected shape: the answer is taken as it is
                    if size and len(page) >= size:
                        truncate("the answer has no list of items: further pages were not requested")
                    break
                if total is not None and len(records) >= total:
                    break
            if style == "next":
                link = document.get(paging.get("next_field", "next")) if isinstance(document, dict) else None
                if not link:
                    break
                next_url = urljoin(url, str(link))
                if _origin(next_url) != _origin(edr.endpoint):
                    truncate("the next link points to another host and was not followed")
                    break
                if next_url in visited:
                    truncate("the next link repeats")
                    break
                if provenance.pages >= max_pages:
                    truncate(f"stopped at the limit of {max_pages} pages")
                    break

        provenance.rows = len(records)
        provenance.fetched_at = datetime.now(UTC)
        return Pull(records, provenance)
