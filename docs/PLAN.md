# PLAN: Rosetta, DS2 pilot data explained

Build plan for the DS2 hackathon "Make the Pilot Data Make Sense", Friday 4 December 2026. Read together with CLAUDE.md.

## 1. Goal and how it scores

The challenge: make the real pilot data understandable to the people who need it. The organisers' judging:

| Criterion | Points | What earns them here |
|---|---|---|
| Usefulness for the DS2 use cases | 40 | Each pilot's data explained for its own people; data cards that work on any IDT dataset |
| Demo video (4 minutes) | 40 | Three people, three languages, one agent; the data visibly arriving through the Connector |
| Technical quality | 20 | "Works reliably on more than the one question in the video": tested question bank, no invented numbers, works without an LLM |
| DS2 bonus | up to 15 | 5 for the chart on the Marketplace by 17:30, 10 more if it works when the organisers deploy it later |
| Extra bonus (size not published) | ? | Two pilots side by side (air, bikes); the same answer in Greek, Slovenian and Romanian |

## 2. What people get

| Person | Language | Example question | Tool |
|---|---|---|---|
| Farmer, Greece | Greek | "Did the fields that got more water yield more?" | water_vs_yield |
| City officer, Murska Sobota | Slovenian | "Where was the air worst yesterday, and is traffic to blame?" | explain_air |
| Commuter, Cluj-Napoca | Romanian | "Where can I park and take a bike near the centre right now?" | mobility_now |
| Anyone | any | "How does Murska Sobota's air compare with Cluj's?" | compare_air |
| Data consumer | any | "What is in this dataset, and can I trust it?" | data_card, quality_check |
| Data owner | any | "How was my data used?" | dataset_usage |

## 3. Stack and layout

- Python 3.12. Dependencies (nothing else without asking): fastapi, uvicorn[standard], httpx, pandas, numpy, pyyaml, anthropic (the official Claude SDK); for development: pytest.
- Front end: plain HTML, CSS and JavaScript in web/, served by FastAPI. No build step, no framework.
- Port 8080 everywhere (it matches the DS2 module chart's default).

```
ds2-rosetta/
  CLAUDE.md  docs/PLAN.md  .claude/settings.json  .gitignore  .env.example
  requirements.txt  requirements-dev.txt  Dockerfile  docker-compose.yml
  config/datasets.yaml
  rosetta/
    config.py              settings from environment variables
    main.py                FastAPI app, API endpoints, static files
    connector/edc.py       DS2 Connector client
    catalog/registry.py    loads config/datasets.yaml
    store.py               records, provenance and status per dataset
    ingest/parse.py        JSON, NDJSON, CSV, GeoJSON, NGSI-LD to records
    ingest/fetch.py        CLI: --list, --dataset <id>
    cards/profile.py  cards/quality.py  cards/show.py (CLI)
    insights/air.py  agri.py  mobility.py  geo.py  query.py
    agent/llm.py  tools.py  chat.py  guard.py  templates.py  router.py  llm_check.py  eval.py
    agent/prompts/system.md
    usage.py               usage log for the owner view
  web/index.html  web/styles.css  web/app.js
  mock/connector.py  mock/datasets.py
  tests/  tests/question_bank.yaml
  deploy/cont/             CONT chart (Phase 6)
```

## 4. Settings (environment variables, from .env)

| Variable | Default | Meaning |
|---|---|---|
| ROSETTA_MODE | synthetic | synthetic (in-process test data, no Connector), live (through a Connector: the mock or the real one), replay (emergency: last saved snapshots) |
| ROSETTA_DATASETS_FILE | config/datasets.yaml | Dataset registry |
| ROSETTA_EDC_MANAGEMENT_URL | (empty) | Connector management API base, e.g. https://<host>/api/management |
| ROSETTA_EDC_API_KEY / ROSETTA_EDC_API_KEY_HEADER | (empty) / X-Api-Key | Management API key, if the sandbox needs one |
| ROSETTA_EDC_PROTOCOL | dataspace-protocol-http | Transfer protocol |
| ROSETTA_EDC_TRANSFER_TYPE | HttpData-PULL | Transfer type |
| ROSETTA_EDC_AUTH_PREFIX | (empty) | Prefix before the data-plane token, e.g. "Bearer " if the sandbox needs it |
| ROSETTA_EDC_VERIFY_TLS | true | TLS check for the Connector |
| ROSETTA_EDC_NEGOTIATIONS_PATH, _AGREEMENTS_PATH, _TRANSFERS_PATH, _STATE_PATH, _DATAADDRESS_PATH | section 5's paths | Management API paths (all prefixed ROSETTA_EDC; {id} is the transfer id) |
| ROSETTA_EDC_POLL_INTERVAL / ROSETTA_EDC_POLL_TIMEOUT | 0.5 / 20 | Seconds between transfer state checks, and before giving up |
| ROSETTA_LLM_PROVIDER | template | anthropic or template |
| ROSETTA_LLM_API_KEY | (empty) | Claude API key (never ANTHROPIC_API_KEY) |
| ROSETTA_LLM_MODEL | claude-sonnet-5-5 | Fallback for cost or speed: claude-haiku-5-5 |
| ROSETTA_LLM_EFFORT | low | low, medium, high, xhigh or max |
| ROSETTA_DEFAULT_LANG | en | en, sl, ro or el |
| ROSETTA_DATA_DIR | ./data | Snapshots and usage log |
| ROSETTA_EDR_FILE | edrs.json in ROSETTA_DATA_DIR | Endpoints and tokens fetched by hand in the DS2 Portal |
| ROSETTA_EDRS_JSON | (empty) | The same JSON as that file; used only when there is no file. Holds tokens: never logged |
| ROSETTA_USAGE_LOG_QUESTIONS | true | Store question text in the usage log |
| ROSETTA_APP_NAME | Rosetta | Name shown in the UI |

## 5. The DS2 Connector flow

This is the flow expected from the DS2 Connector guide (an Eclipse Dataspace Connector, EDC, management API v3). Confirm it against the hackathon guide at 10:15 and keep every path configurable. The 15 datasets are already acquired by the sandbox's consumer Connector, so agreements exist and each dataset gets its own access token through a transfer.

1. **Negotiations:** POST {mgmt}/v3/contractnegotiations/request with a QuerySpec body `{"@context": {"@vocab": "https://w3id.org/edc/v0.0.1/ns/"}, "@type": "QuerySpec", "offset": 0, "limit": 200}`. Each item has `contractAgreementId` and `counterPartyAddress` (the provider's DSP endpoint, e.g. https://<provider>/api/dsp).
2. **Agreements:** POST {mgmt}/v3/contractagreements/request (same body). Each item has `@id` and `assetId` (the dataset id). Join to the negotiations on the agreement id to get the provider address.
3. **Transfer:** POST {mgmt}/v3/transferprocesses with `{"@context": {"@vocab": "https://w3id.org/edc/v0.0.1/ns/"}, "@type": "TransferRequest", "counterPartyAddress": "...", "contractId": "<agreement id>", "protocol": "dataspace-protocol-http", "transferType": "HttpData-PULL"}`. The response `@id` is the transfer process id.
4. **State:** GET {mgmt}/v3/transferprocesses/{id}/state until `state` is STARTED (poll every 0.5 s, time out after 20 s).
5. **Endpoint and token (EDR):** GET {mgmt}/v3/edrs/{id}/dataaddress returns `endpoint` and `authorization` (the dataset's access token).
6. **Data:** GET {endpoint}[/path][?query] with header `Authorization: {ROSETTA_EDC_AUTH_PREFIX}{token}`.

Rules for the client:
- Read JSON-LD keys tolerantly: plain (`assetId`), prefixed (`edc:assetId`) or full IRI (`https://w3id.org/edc/v0.0.1/ns/assetId`); values may be wrapped as `{"@value": ...}` or one-item lists.
- Cache one EDR per dataset; on 401 or 403, start one new transfer and retry once.
- Paging and query parameters come from the registry (page/size, offset/limit or a next link; a maximum number of pages).
- Every pull returns records plus provenance: dataset, agreement id, transfer id, fetched_at, rows, pages.
- Log every call (method, path, status, duration; never tokens) for the UI's Connector panel.
- One failing dataset never affects the others; the last good copy is kept and marked stale.
- Page through agreements and negotiations; use the newest agreement per asset. Retry a 404 from the EDR call within the poll timeout.
- Use the EDR endpoint exactly as returned. Follow next links only on the same host. The management key goes to the management API only. Logged paths have no query string.
- Data pages stop on an empty or repeated page, not a short one; provenance says truncated when pages may be missing.
- Each good pull overwrites data/snapshots/<id>.json; a failed write is logged and the pull still counts.
- Timestamps are time-zone-aware, in the dataset's zone; a time without an offset is local time there.

## 6. The 15 datasets

From the organisers' brief. Real formats, field names and the Greek asset ids arrive at 10:15 on the day.

| Asset id | Pilot | Kind | What it holds (brief) | Used by |
|---|---|---|---|---|
| moms-settlements | SI | geo | Settlements of the municipality | data card, place names |
| moms-city-districts | SI | geo | Districts of Murska Sobota | explain_air (which district) |
| moms-streets | SI | geo | Streets of the municipality | explain_air (nearest street) |
| moms-air-quality-sensors | SI | metadata | Where each sensor sits and what it measures | explain_air, compare_air |
| moms-air-qualkity-measurements | SI | readings | Readings from those sensors (keep the typo in the id exactly) | explain_air, compare_air |
| moms-traffic-counters | SI | metadata | Where each traffic counter sits | explain_air (traffic link) |
| moms-traffic-count | SI | readings | Counts from those counters | explain_air (traffic link) |
| bike-hire-docking-stations | SI | stations | Bike-hire docking stations in Murska Sobota ("station data": may have no live availability) | compare_bikes |
| ctp-cluj-live-vehicle-positions | RO | live | About 400 vehicles per call: id, label, position, speed, time, route, trip, vehicle type (Tranzy open data API) | data card, query |
| cluj-parking | RO | live | Live occupancy of municipal car parks (SitPark) | mobility_now |
| clujbike-stations | RO | live | Live status of ClujBike stations | mobility_now, compare_bikes |
| cluj-airquality-history | RO | readings | PM10 history for Cluj-Napoca from pulse.eco | compare_air, explain_air |
| (id at 10:15) Greek Crop Yield Data | GR | annual | Crop type, field area, yield per stremma, total yield in kg, 2020 to 2025; paginated; filters startYear, endYear, db_project | water_vs_yield |
| (id at 10:15) Greek Irrigation Data | GR | annual | Seasonal information, dated irrigation events per field, allocated water in m³, 2020 to 2025; same filters | water_vs_yield |
| (id at 10:15) Greek Soil and Weather Sensor Data | GR | readings | UTC timestamp, field id, measured values; filters prefecture, field, dates, measurement type | data card, query |

## 7. Registry and context pack: config/datasets.yaml

One entry per dataset:

- `id`, `pilot` (gr, si, ro), `title`, `kind` (readings, metadata, live, annual, geo, stations), `persona`, `default_lang` (el, sl, ro)
- `access`: asset id or hint, optional data-plane path and query parameters, paging, filters
- `timezone`: the pilot's time zone (Europe/Ljubljana, Europe/Bucharest, Europe/Athens)
- `ttl_seconds`: about 60 for live feeds, 3600 for history
- `roles`: which field is the time, the entity id, latitude/longitude or geometry, the measures. Inferred by the profiler; the YAML only overrides.
- `fields`: meaning and unit per field, in plain words
- `relations`: for example measurements.sensor_id to sensors.id; irrigation.field_id to yield.field_id
- `reference`, `conversions`, `codes`, `caveats`

Only put in facts from the brief, the data itself, DARC answers (DS2's metadata chatbot) or these verified values:

- 1 stremma = 1,000 m² = 0.1 ha. Yield in kg per stremma divided by 100 = tonnes per hectare.
- PM10: EU limit 50 µg/m³ as a daily mean, at most 35 days a year; 40 µg/m³ as an annual mean. WHO 2021 guideline: 45 µg/m³ over 24 hours. PM2.5: WHO 2021 guideline 15 µg/m³ over 24 hours.
- Codes such as vehicle types: leave empty until confirmed from the data or DARC. Never guess.
- Population figures in the brief use different definitions (Murska Sobota "and the region" about 50,000; Cluj-Napoca 420,000+). Don't compute per-resident comparisons from them.

## 8. Mock Connector and synthetic datasets (mock/)

- A FastAPI app on port 19193 implementing section 5's endpoints under /api/management, plus a data plane that serves the dataset matching the token: some datasets share /public, the others get /public/<asset id> and refuse other datasets' tokens.
- Datasets are published under the registry's access.asset_id. Data plane responses carry X-Rosetta-Test-Data: true, so mock data is labelled TEST DATA even in live mode.
- All 15 datasets, synthetic, every name prefixed SYN; one agreement and one token per dataset; deliberately different formats (nested JSON, GeoJSON, an NGSI-LD-like one, a semicolon CSV with decimal commas); Greek datasets paginated with the brief's filters.
- Planted patterns for tests:
  - Cluj PM10 peaks at rush hours; Murska Sobota PM10 peaks in the evening; overlapping periods.
  - Cotton yield rises with water, maize doesn't, wheat has too few fields.
  - Some ClujBike stations are empty.
  - One Murska Sobota sensor is silent for 3 days; one negative PM value.
  - Murska Sobota bike stations have no availability field.
- Optional setting MOCK_API_KEY: when set, the management API requires it.

## 9. Data cards and quality (rosetta/cards/)

- Flatten records; infer each field's type (number, integer, category, text, datetime, id, latitude, longitude, geometry, boolean).
- Per field: % filled, distinct values, examples, min/median/max, meaning and unit from the context pack.
- Per dataset: rows, period covered, usual interval, entities, freshness (age of the newest record), relations, conversions.
- Quality flags:
  - gaps: an entity silent for more than 3 times its usual interval
  - stuck values: 6 or more identical in a row
  - impossible values, from the context: negative PM, humidity over 100, occupancy over capacity
  - outliers: robust z-score over 6
  - duplicates: same entity and time
  - missing fields
  - overall: ok, warning or poor
- `python -m rosetta.cards.show <id>` prints a card in the terminal.

## 10. Tools

Every tool returns facts (JSON) plus `sources` (dataset ids, agreement ids, fetch times).

| Tool | Arguments | Returns |
|---|---|---|
| list_datasets | pilot? | id, pilot, title, kind, status (ok, stale, unavailable), rows, fetched_at |
| data_card | dataset_id | Section 9's card |
| quality_check | dataset_id | Section 9's flags and the overall rating |
| query_dataset | dataset_id, measure, aggregate (latest, mean, min, max, sum, count), group_by?, where? (field, op, value), period?, top_n? | Up to 20 rows plus totals. Fields are checked against the profile; unknown fields are rejected. |
| explain_air | city (murska-sobota or cluj), period? | Sensors; mean and max PM10 (PM2.5 if present); days over 50; worst place (sensor, street, district); peak hours; likely cause with evidence and confidence (traffic link only where traffic data exists); coverage. No alert levels. |
| compare_air | period? | Both cities side by side under the same limits; the shared period if there is one, otherwise each period stated; differences in pattern |
| water_vs_yield | crop?, year? | Fields matched and match rate. Per crop: fields, median water (m³ per stremma), median yield (kg per stremma and t/ha), Spearman correlation with its strength (none below 0.2, weak below 0.4, moderate below 0.6, strong above; "too few fields" under 8); example fields. Worded "in this data", never causal. |
| mobility_now | near? (default: a configured point in Cluj's centre) | Car parks (free, capacity, % free, nearest bike station with distance, bikes and docks); bikes in total; empty stations; data age |
| compare_bikes | none | Stations, docks and available bikes per city; says so when Murska Sobota's data has no availability |
| dataset_usage | dataset_id? | Owner view: questions per dataset, last used, languages, tools, fields, the latest 3 questions (unless ROSETTA_USAGE_LOG_QUESTIONS=false) |

Likely-cause logic for air, always worded "most consistent with":
- Heating: evening peak above the rush-hour level; higher on cold days.
- Traffic: peaks at rush hours; lower at weekends after allowing for weather; correlated with traffic counts.
- Regional: all sensors rise and fall together.
- Unclear: otherwise.

Geometry in plain Python: point in polygon (ray casting on GeoJSON Polygon and MultiPolygon), point-to-line distance for the nearest street, haversine for metres.

## 11. The agent

- **LLM loop (rosetta/agent/llm.py, chat.py):** the official anthropic SDK; model ROSETTA_LLM_MODEL, effort ROSETTA_LLM_EFFORT; max_tokens 2,000 (thinking counts against it); timeout 30 s, no SDK retries, about 60 s per question; up to 5 tool steps. If the model fails, claude-haiku-5-5 is tried once, then the template. After a tool_use response, append the assistant's full content unchanged (every block), then the tool results. Gather every tool result's facts for the guard.
- **System prompt (prompts/system.md):** the rules in CLAUDE.md; answer in the selected language; a tone for each person; answers under 120 words unless asked for more; end with a sources line built by code.
- **Guard (guard.py):** extract every number from the answer and accept it only if it matches a fact: equal to it rounded to 0, 1 or 2 decimals, or within 1%. Always allowed: 0 to 10, 12, 24, 60, 100, 1,000, years 1990 to 2035, and dates and times present in the facts. Ignore numbers inside dataset ids, pollutant names (PM10, PM2.5, NO2, CO2, O3) and the sources line. Read locale formats: decimal commas ("3,8") in Slovenian, Romanian and Greek; thousands separators (".", ",", a space, a no-break or narrow no-break space); percentages. If numbers are rejected, retry once and tell the LLM which ones; then fall back to the template text.
- **Templates and router (templates.py, router.py):** deterministic English text for every tool, and a keyword router in the four languages, so the agent answers with no LLM key. Answers show "Written by: template".
- **Usage log (usage.py):** every answer appends to ${ROSETTA_DATA_DIR}/usage.jsonl: time, language, question (unless disabled), tools, datasets, fields, agreements. /api/usage aggregates it.
- **Checks:** `python -m rosetta.agent.llm_check` (one call plus one tool call with the real key) and `python -m rosetta.agent.eval` (the question bank against the real LLM: pass or fail, latency, guard rejections). Both run only when Pablo asks.
- **Question bank (tests/question_bank.yaml):** 20 questions (5 per pilot, plus cross-pilot, consumer and owner questions) in all four languages, each with the expected tool. pytest runs them in template mode.

## 12. UI (web/)

- **Header:** app name; data badge (LIVE · DS2 Connector, TEST DATA, or SNAPSHOT for the emergency fallback); language selector EN · SL · RO · EL.
- **Left:** the three pilots with their datasets (status dot, rows, fetch time). Clicking one opens its data card.
- **Tabs:**
  - Ask: chat, with three suggested questions per pilot in the selected language. Slovenian, Romanian and Greek strings are drafts, marked as such in a comment.
  - Data card
  - Side by side: air and bikes, Murska Sobota and Cluj-Napoca
  - For data owners: usage
  - DS2 Connector: the call log
- **Every answer** shows "Written by" and its sources.
- **Readable in a 1080p screen recording:** base font 16 px, answers 18 px.
- **API:** /healthz, /readyz, /api/datasets, /api/datasets/{id}/card, /api/ask (POST: question, lang), /api/compare/air, /api/compare/bikes, /api/usage, /api/connector/log, /api/refresh (POST).

## 13. Phases before the event

Times are Claude Code wall time including your reviews:
- **Everything:** about 10 h 45.
- **Must-before:** Phases 0, 1, 2, 4 and 5, about 7 h 30.
- **If time is short:** do Phases 0, 1 and 2, Phase 4 without the router and eval, and Phase 5 with only Ask, Data card and Connector (about 5 h 30). Build Phase 3 on the day against real samples.

### Phase 0: scaffold and safety (30 min, must)
- requirements.txt and requirements-dev.txt; rosetta/config.py; FastAPI app where /healthz returns 200 {"status": "ok"} whenever the process is up (it never touches the data, the Connector or the LLM) and / serves web/index.html; .env.example (every variable in section 4, no secrets); pytest setup.
- Hermetic tests: conftest forces ROSETTA_LLM_PROVIDER=template, clears ROSETTA_LLM_API_KEY and makes any real network call fail.
- Done when: `python -m pytest -q` passes; `uvicorn rosetta.main:app --port 8080` shows a page; `git status` shows no .env.

### Phase 1: registry, Connector client, mock Connector (2 h, must)
- config/datasets.yaml with all 15 entries; rosetta/catalog/registry.py; rosetta/connector/edc.py (section 5); rosetta/store.py; rosetta/ingest/parse.py; `python -m rosetta.ingest.fetch --list` and `--dataset <id>` (saves a sample to data/snapshots/).
- mock/ with all 15 datasets (section 8).
- Done when: tests pull every mock dataset end to end through the full Connector flow; one dataset's token is rejected for another; paging collects every page; one failing dataset leaves the rest working.

### Phase 2: data cards and quality (1 h 30, must)
- Section 9.
- Done when: every mock dataset has a card; each planted problem is flagged; the stremma conversion is correct.

### Phase 3: insights (2 h 30, before the event if time allows, otherwise on the day)
- Priority order: compare_air, water_vs_yield, mobility_now, explain_air (with districts and streets), compare_bikes, query_dataset.
- Done when: the planted patterns are found and worded "most consistent with"; district assignment and the nearest bike station are correct; a shared period is detected when there is one.

### Phase 4: the agent (2 h, must)
- Section 11.
- Done when: guard tests pass in all four languages; the app answers with no key; the question bank passes in template mode.

### Phase 5: UI (1 h 30, must)
- Section 12.
- Done when: every tab works against the mock in live mode and in synthetic mode.

### Phase 6: packaging (45 min, can be done after the freeze)
- Dockerfile: python:3.12-slim, non-root user, port 8080, health check on /healthz, copies rosetta/, web/, config/ and mock/ (synthetic mode uses mock/datasets.py).
- docker-compose.yml: mock plus agent.
- deploy/cont/: values on the ds2modulebase5 structure from github.com/ds2-eu/helmtemplates. Set `app.port: 8080` and `app.env: true`, with every setting under `config`: the chart's ConfigMap template writes `config` as environment variables, so quote every value. Set `image.privateRegistry.enabled: false` for a public image. Use a component name without "-". Wrap it in the example chart from the 10:15 walk-through.
- README: run, configure datasets, deploy.

## 14. On the day

1. **10:00 to 10:45:** write in docs/DAY-NOTES.md (no secrets):
   - the sandbox address
   - the Connector management URL and its auth header
   - how each dataset's token is obtained
   - the Greek asset ids
   - the Marketplace steps
   - how to send API keys privately
   - the hackathon repository link

   Secrets go only in .env.
2. **.env:** set ROSETTA_MODE=live, ROSETTA_EDC_MANAGEMENT_URL, and ROSETTA_EDC_API_KEY with its header if needed.
3. **Check the ids:** run `python -m rosetta.ingest.fetch --list`, compare the asset ids with config/datasets.yaml, and fix them.
4. **Each dataset:**
   1. `python -m rosetta.ingest.fetch --dataset <id>`
   2. `python -m rosetta.cards.show <id>`
   3. Fix roles, meanings and relations in datasets.yaml (ask DARC what fields mean).
   4. Check the insight that uses it.

   Order: Slovenia air; Romania air, bikes and parking; Greece yield and irrigation; then the rest.
5. **Checkpoints:**
   - 12:30: Slovenia and Romania air working on real data.
   - 13:30: the side-by-side view works. If not, stop adding pilots.
   - 15:00: Greece works. If not, leave it out of the video.
   - 15:45: run the question bank with the real LLM; fix only failures.
   - 16:15: freeze.

## 15. After the freeze (16:15 to 17:30)

Video first, because it is worth 40 points. The rules ask you to say in it which parts were built before the event. Then the chart, which is bonus:

1. Build the image, push it to GHCR (GitHub Container Registry) as a public image, set the CONT values, and upload to the Marketplace.
2. Open the GitHub issue titled "Marketplace Published Agent Rosetta". Include:
   - what it does (2 lines)
   - the datasets it uses
   - the deployment parameters (environment variable names and non-secret values)
   - "API key sent privately as instructed"
   - a screenshot of the upload

## 16. Prompts for Claude Code on the day

- **Connector:** "The hackathon guide shows these Connector calls: <paste>. Compare them with rosetta/connector/edc.py and adapt the client so `python -m rosetta.ingest.fetch --list` works against the sandbox. Keep the mock working and add tests for the new flow."
- **A new real dataset:** "Real dataset <id> is fetched; a sample is in data/snapshots/. Update its entry in config/datasets.yaml (roles, meanings, units, relations) so `python -m rosetta.cards.show <id>` gives a correct card. Change config before code. Show me the card."
- **An insight on real data:** "Make <tool> work on the real data for <datasets>. Show me three numbers from its facts that you checked by hand against the sample."
- **Question bank:** "Run `python -m rosetta.agent.eval` with the real LLM. List the failures and fix only real bugs. Change prompts only as far as a failure needs."
- **Freeze:** "It's 16:15: no more features. Update .env.example and the CONT values with every environment variable we use (no secrets). Build the image, and print the docker and helm commands for me to run."
