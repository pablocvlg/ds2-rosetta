# Overnight runs, 4 December 2026

## Run 13: UI redesign for the video

- New: `/api/datasets/{id}/status` (loader), `/api/charts`, `/api/map`; `web/charts.js`; Leaflet 1.9.4 in
  `web/vendor/leaflet/` (from the npm registry, checksum matched, licence kept).
- Hero tone: the `--hero-*` variables at the top of `web/styles.css`.
- The photos are used as they are, about 4 MB each: no ImageMagick or ffmpeg found.
- Map tiles come from openstreetmap.org, so the map's background needs internet access.
- Air colours on the map use each sensor's latest single reading (grey after 24 hours).
- Checked in headless Edge on synthetic data, and the new endpoints against the mock in live mode.
  **Not checked on the real data.** Restart the app before recording.
- New Slovenian, Romanian and Greek strings are drafts.

## Run 12: Greek air

- Only `?page=N` works and there is no total: the last page is found by doubling and bisecting, kept for
  the day in `data/lookup/`, and only the pages with the newest 31 days are read.
- `-9999` is missing data; a row repeated at a page boundary is dropped.
- `compare_air` shows Greece as a third column with its own period, never set against the other two.
- **TO CONFIRM:** the times are Greek local time.

Set the new tokens with `python -m rosetta.ingest.edr set <id>`: `gr-air-quality-v2`, `gr-crop-yield`,
`gr-irrigation`, `cluj-parking`, `clujbike-stations`, `cluj-airquality-history`.

## Run 11: Greek yield and irrigation

- Both answer `{data, meta}` with offset and limit (200); all pages are fetched.
- `water_vs_yield` joins on `fieldId` and year, uses complete seasons with an area, and gives each crop
  both across fields and within fields (year-to-year). Volumes are called **allocated water**
  (κατανεμημένο νερό), as the DS2 catalogue describes `volumeM3`.
- The cards show rows with no area, area discrepancies, complete and incomplete seasons, events, and the
  numbers in `meta.coverage`.
- Template answers are still in English; Greek wording needs the LLM.

## Run 10: Cluj air

- `cluj-airquality-history` is a plain list, one row per day and type, values as text. With one value a
  day there is no daily pattern, so `explain_air` for Cluj usually names no likely cause.
- `compare_air` is day by day: Murska Sobota's value is the mean of its sensors' daily means, over the
  days both cover (listed in the answer). In live mode it asks Murska Sobota for at most `compare_days`
  (30) days ending at Cluj's newest day.
- **TO CONFIRM:** that `sensorId` -1 is city-wide.

## Run 9: Cluj car parks and bike stations

- `cluj-parking` and `clujbike-stations` are plain lists with no paging, read as the Portal serves them.
  Field roles are set in `config/datasets.yaml`.
- A car park with "NA" is listed as "not reporting", never as 0 free. Inactive bike stations
  (`IsActive` other than "1") are left out and counted. Bike data has no time: its age is the fetch age.

## Run 8: the real Slovenian formats

Done against the mock in those formats; **not tried against the real Portal**.

- **Tokens:** `python -m rosetta.ingest.edr set <id>` for `moms-air-qualkity-measurements`,
  `moms-traffic-count`, `moms-get-geo`, `moms-city-districts`, `moms-streets`, `moms-settlements`.
  `moms-air-quality-sensors` and `moms-traffic-counters` are gone; delete any saved entry by hand.
- **Window:** air 7 days, traffic 30 days, 200 rows a page, at most 150 pages (the newest are kept).
  With no rows in the window, the newest 50 pages are read and the data's end date is noted. All under
  `access:` and `direct:` in `config/datasets.yaml`.
- **Get Geo:** one call per id (sensors, counters, districts, streets), 4 at a time, cached for good in
  `data/lookup/moms-get-geo.json`. The first load makes a few hundred calls. A failed lookup leaves that
  item without a shape and is asked again next time. Delete the file to ask again for everything.
- **Traffic link:** only over hours both datasets cover. Otherwise the answer says when the traffic data
  ends and judges the cause from the daily pattern alone.
- **TO CONFIRM:** the traffic count's unit; the shape of `moms-settlements`; the asset ids (direct mode
  does not use them).

## Run 7: three fixes

- **Snapshots:** in live mode a failed pull with nothing in memory loads the last snapshot from
  `ROSETTA_DATA_DIR`, marked stale and SNAPSHOT. It needs that folder to survive the restart: a
  container with no volume loses it.
- **Chart:** `ROSETTA_LLM_PROVIDER` is `anthropic`; with no key, answers come from the templates.
- **`ROSETTA_EDRS_JSON`:** direct entries as JSON, used only when there is no `edrs.json`. The chart puts
  `config` in a ConfigMap, not a Secret, so tokens set there are readable by anyone who can read it.

## Run 6: the chart

`deploy/cont/rosetta`, from the organisers' template (`ds2modulebase4` 1.0.0, port 8080, image
`rosetta:1.0.0`). `helm lint` and `helm template` pass; it has not been deployed.

- The image `rosetta:1.0.0` still has to be built, checked and put where the platform pulls from.
- It starts with synthetic TEST DATA and template answers. For LLM answers the organisers set the key.
- `image.privateRegistry` is not set (PLAN section 13 suggests `enabled: false` for a public image).

## Run 5: direct mode (endpoints and tokens fetched in the Portal)

For each dataset: Portal → Request Access → Transfer with Saved Agreement → Fetch Data. Then, in the
project folder:

```
source .venv/bin/activate
python -m rosetta.ingest.edr set <dataset-id>     # endpoint shown, token hidden
python -m rosetta.ingest.edr list                 # host and date, never the token
python -m rosetta.ingest.fetch --dataset <id>     # check it
```

Set `ROSETTA_MODE=live` in `.env`. No management URL is needed. A dataset with no entry still uses the
management flow, so it shows as unavailable when there is no management URL. A new token is picked up
without a restart (within 60 s).

- Saved to `data/edrs.json` (permissions 600, git-ignored, denied to Claude). `ROSETTA_EDR_FILE` moves it;
  the deny rule covers only the default path.
- The header is `Authorization: <token>`, whatever `ROSETTA_EDC_AUTH_PREFIX` says.
- 401 or 403: "token expired: fetch a new one in the Portal", no retry. The last good copy is kept as
  stale (after a restart it comes from the snapshot, see Run 7).
- Paging and time filters for direct entries are `direct_defaults` in `config/datasets.yaml`, **TO
  CONFIRM**: `page`/`pageSize`/`total`/`items`, `fromTime`/`toTime`, 500 per page, at most 200 pages.
  Override per dataset under `direct:` (path, query, paging, filters). To limit a period, set
  `direct: {query: {fromTime: ...}}`.
- An answer with no `items` list is read as it comes, in one request.
- Tested only against the mock (`/direct/<asset id>`), never against the real Portal.
- The deployed chart or container has no `edrs.json`: use `ROSETTA_EDRS_JSON` there (Run 7).

Done, committed and pushed: Phases 0 to 5, and Phase 6's Docker files (image not built yet, see Run 4).
**Next: build and check the image, then `deploy/cont/`.**

## Try it (synthetic data)

```
source .venv/bin/activate
python -c "import json; from rosetta.library import Library; from rosetta.insights.air import explain_air; print(json.dumps(explain_air(Library(), 'ms', 'yesterday'), indent=1, ensure_ascii=False))"
```

For live data, put `from dotenv import load_dotenv; load_dotenv('.env');` at the start of the Python line.
I never read your `.env`.

## Run 4: Phase 6, the Docker part

Written, committed and pushed: `Dockerfile`, `.dockerignore`, `docker-compose.yml`, `README.md` and the
60 s limit on `POST /api/refresh`. 448 tests pass.

**NOT done: the image has never been built or run.** Docker Desktop's engine was not answering.
Start Docker Desktop, then in the project folder:

```
docker build -t rosetta:local .
docker run -d --name rosetta-check -p 8080:8080 rosetta:local
curl http://localhost:8080/healthz
curl http://localhost:8080/api/datasets        # expect synthetic, TEST DATA, 15 datasets
sleep 40; docker inspect -f '{{.State.Health.Status}}' rosetta-check     # expect healthy
docker logs rosetta-check                      # expect no keys or tokens
docker run --rm rosetta:local env              # expect no key variables with values of yours
docker run --rm rosetta:local find /app -name '.env*'                    # expect nothing
docker rm -f rosetta-check
docker compose --env-file /dev/null up --build     # expect LIVE-mode TEST DATA on port 8080
```

`env` also shows a `GPG_KEY` from the Python base image: it is a public signing key fingerprint.

**Checked without Docker:** the app started from a copy holding only `rosetta/`, `web/`, `config/` and
`mock/`, with an empty environment: `/healthz` ok, `/api/datasets` synthetic with 15 datasets ok, a
second refresh ignored. This used the project's .venv, so it does not test the image's install, user,
permissions or health check.

**Choices I made**
- **Refresh:** an ignored request answers 200 with the current list and `"refreshed": false`.
- **Image:** user 10001; `ROSETTA_DATA_DIR=/app/data`; `requirements.txt` only. `tests/` is left out, so
  `rosetta.agent.eval` does not run inside the image.
- **Compose:** no LLM key and no `env_file`, so template answers. Port 8080 on this machine only; the
  mock's port is not published. `--env-file /dev/null` stops compose reading `.env` at all.
- `.dockerignore` also excludes every `.env.*`. There is a `.env.save` in the project folder (I did not
  open it). Git ignores it; delete it if you do not need it.

**Left:** the checks above, then `deploy/cont/` after the 10:15 walkthrough.

## Run 3: second half of Phase 5

Ask, Side by side and For data owners tabs, `/readyz`, `POST /api/refresh`, the "Source" row and local
times. All five tabs checked in headless Edge at 1920 × 1080: synthetic mode, and live mode against the
mock Connector. No LLM was called.

**Before you record: `data/usage.jsonl` is full of test entries.** Tests were writing to it (fixed now).
It had 883 lines, all stamped 09:30:00 UTC, the tests' fixed clock. I did not delete it. If you have
nothing to keep: `rm data/usage.jsonl`.

**Choices I made**
- **Times:** the page and the sources lines use the browser's zone. The page sends `tz` to `/api/ask`;
  without it the sources line says UTC. A bare date, or midnight, is shown as a date and not converted.
- **Still in the pilot's local time, with no zone:** rush, evening and peak hours, and times written
  inside answer text and quality messages. They describe the pilot's day.
- **Suggested questions** are copied from the question bank (a test checks this).
- **Side by side** is not written to the usage log: looking is not asking. The page says so.
- **`/readyz`** is 503 only when the settings or the registry cannot be read. It pulls nothing;
  unavailable datasets and no LLM key still count as ready.
- **`/api/refresh`** pulls all datasets again. It is API only (no button) and has no authentication.
- The new Slovenian, Romanian and Greek interface strings are drafts. Findings in Side by side are in
  English.

**Left:** Phase 6 (packaging).

## Run 2: Connector log and Phase 3

**Connector log.** Every line now names its dataset, and the UI has a Dataset column. The two agreement
queries cover all assets; they are logged under the dataset whose pull needed them. Only
`fetch --list` makes calls with no dataset. I did not look at the new column in a browser.

**Tools** (`rosetta/insights/`). Each returns `tool`, `status`, `facts`, `sources`, `labels`.

| Tool | On the synthetic data |
|---|---|
| `air.compare_air(lib, period=None)` | shared period of 29 days; Murska Sobota evening peak, Cluj rush-hour peaks |
| `agri.water_vs_yield(lib, crop=None, year=None)` | cotton strong, wheat too few fields, maize weak ("could easily be chance") |
| `mobility.mobility_now(lib, near=None)` | nearest bike station per car park, two empty stations |
| `air.explain_air(lib, city, period=None)` | Murska Sobota: heating, low confidence, no link with traffic counts; Cluj: traffic, medium |
| `mobility.compare_bikes(lib)` | says Murska Sobota has no availability field |
| `query.query_dataset(lib, id, measure, aggregate, group_by, where, period, top_n)` | unknown fields are rejected with the real names |

Tested with other field names and shapes, with datasets unavailable, and live through the mock
Connector. District, street and nearest-station results are checked against separate calculations.

## At 10:15: if a tool cannot find a field

Set it under the dataset's `roles` in `config/datasets.yaml`. No code change is needed.

| Data | Role keys the tools read (besides `time`, `entity`, `latitude`, `longitude`, `geometry`) |
|---|---|
| Air readings | `pm10`, `pm25`, `temperature` (a column, or a measurement type), `value`, `variable`, `position` |
| Sensors, districts, streets, counters | `name`, `position` |
| Traffic counts | `count` |
| Yield | `field`, `crop`, `project`, `area`, `yield_per_area`, `yield_unit`, `total_yield` |
| Irrigation | `field`, `project`, `water`, `water_unit`, `water_per_area` |
| Car parks | `name`, `free`, `occupied`, `capacity`, `centre` |
| Bike stations | `name`, `bikes`, `docks_free`, `capacity` |

**Check these by hand on the real data:**
1. **Yield and water units.** I added `yield_unit: kg/stremma` and `water_unit: m³` from the brief. If the
   real fields are in other units, set `fields.<name>.unit`.
2. **ClujBike and parking field names.** A field counts as "available" or "free" only if its name says
   so. Names such as "occupied spots" are not guessed to mean bikes: set `roles.bikes`.
3. **Centre of Cluj.** `46.7700, 23.5900` is my choice; change `cluj-parking` → `roles.centre`.
4. **PM unit.** If the data states none, the facts say µg/m³ is assumed.
5. **Text positions** such as "46.7,23.5" are read as latitude, longitude.

## Choices I made in Phase 3

**Air**
- **Shared period:** the calendar days on which both cities have PM10. With none, each city states its own.
- **Daily mean:** only days with at least 75% of a typical day's hours count towards limits.
- **Rush hours** are 07:00–10:00 and 16:00–19:00; **evening** is 19:00–23:00.
- **Short periods:** for fewer than 7 days (such as "yesterday"), the worst place and levels use the
  period asked, and the likely cause uses the 28 days ending there. The facts say which.
- **Confidence** is only ever low or medium. Heating needs colder days as well as the evening peak to
  reach medium.

**Farming**
- Each field counts once (its median over the matched years), so six years do not look like six fields.
- A missing field area is derived from total kg divided by kg per stremma.
- A weak correlation is worded as possibly chance.

**All tools**
- Impossible values are left out of air and query figures, and repeated records count once.
- **Query:** "latest" gives one row per entity; at most 20 rows, with the number of groups stated.

**Changes to earlier code** (none was a bug fix)
- `connector/edc.py`: the dataset id is passed down to the call log (your item 1).
- `library.py`: added `now()` and a cached `table()` for the tools.
- `config/datasets.yaml`: the two units and the centre above.
- No new dependencies.

## Known limits

- With several years of air data, the likely cause mixes seasons unless a period is asked for.
- Field ids must match exactly between yield and irrigation ("F1" and "F01" do not join).
- The synthetic data has no day over the EU PM10 limit, so those counts are all 0 in test mode.
- Findings and notes from the tools are in English; Phase 4 words them in the other languages.
- If a sandbox dataset hangs, the first status load can take a while; the names appear straight away.
- A synthetic window that includes the autumn clock change shows extra duplicates in the traffic
  counts, because that CSV writes local times without an offset. It does not affect today's window.
- From reading the code, not observed: `mock/connector.py` (its row cache) and the agreement cache in
  `rosetta/connector/edc.py` have very narrow race windows under parallel requests.
- Replay mode with no snapshot gives the terse reason "FileNotFoundError".

## Left to do

- Phase 6 (packaging).
- The Slovenian, Romanian and Greek interface strings are drafts.
- Quality messages, dataset titles and caveats are in English in every language.

## Run 1 (earlier): Phase 2 and the first half of Phase 5

- Data cards and quality for all 15 datasets; all six flag types are planted in the mock and only
  those are flagged. UI: header, dataset list, Data card and DS2 Connector tabs.
- I checked that page in headless Edge at 1920 × 960 with no JavaScript errors.
- **Quality choices:** the outlier scale is the larger of the MAD and the 10th to 90th percentile
  estimates; duplicates also compare categories, depth and event date; a field called `occupancy` up to
  100 is not compared with capacity; a stremma conversion happens only when the unit is stated.
- `#card=<id>`, `#connector` and `?lang=el` in the address open a view directly.
- **Check each real card:** the period and entity fields; Greek yield conversions; any false "No field
  for availability" (add the real word to `any_of`); vehicle type codes (add only confirmed `codes`).
