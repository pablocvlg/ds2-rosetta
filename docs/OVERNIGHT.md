# Overnight run, 4 December 2026

Part 1 (Phase 2) and Part 2 (first half of Phase 5) are done, committed and pushed. 215 tests pass.

## Try it

```
source .venv/bin/activate
python -m rosetta.cards.show moms-air-qualkity-measurements
uvicorn rosetta.main:app --port 8080 --env-file .env
```

Both commands take the mode from your `.env`, which I never read.

## What is done

**Data cards and quality** (`rosetta/cards/`)
- All 15 mock datasets have a card, in synthetic mode and in live mode against the mock.
- All six flag types are planted in the mock, and only the planted ones are flagged:

| Flag | Dataset | Planted problem |
|---|---|---|
| gap | moms-air-qualkity-measurements | SYN-AQ-3 silent for 3 days (already there) |
| impossible | moms-air-qualkity-measurements | one negative PM10 (already there) |
| stuck | moms-air-qualkity-measurements | SYN-AQ-4 temperature, 8 hours (new) |
| duplicate | moms-traffic-count | one repeated row for SYN-TC-2 (new) |
| outlier | gr-soil-weather | one air temperature of 58 (new) |
| missing | bike-hire-docking-stations | no availability field |

- Stremma to hectares and kg per stremma to t/ha are computed from the context pack.
- API: `GET /api/datasets` and `GET /api/datasets/{id}/card`.

**UI** (`web/`)
- Header with name, data badge and EN · SL · RO · EL; datasets by pilot on the left.
- Data card and DS2 Connector tabs, plus `GET /api/connector/log`. Ask is a placeholder.

I checked the page in headless Edge at 1920 × 960: screenshots, and a script that clicked through it
against the live mock with no JavaScript errors. That used Windows Edge with a temporary profile,
deleted afterwards. Still worth a look with your own eyes.

## Choices I made

**Quality checks**
- **Outliers:** the robust scale is the larger of the MAD estimate and the 10th to 90th percentile
  estimate. With MAD alone, the mock's ordinary evening PM peaks counted as hundreds of outliers.
- **Duplicates:** same entity and time, and also the same categories, depth or channel, and (in
  yearly data) event date. This avoids flagging one row per irrigation event or per soil depth.
- **Occupancy:** a field called `occupancy` with values up to 100 may be a percentage, so it is only
  compared with capacity above 100, or when the registry gives it a unit.
- **Overall rating:** poor = no rows, over 5% of rows impossible or duplicated, or most measured
  values empty. Warning = any flag. Otherwise ok.
- **Missing:** a field is expected only if the registry says so (`expected: true`). I added
  availability for the two bike datasets and the car parks. Partly empty fields are flagged too.

**Units and meanings**
- A stremma conversion happens only when the field name states the unit (for example `area_stremma`,
  `yield_per_stremma_kg`) or the registry gives it. `yield_per_stremma` alone is not converted.
- I added no field meanings or units to `datasets.yaml`: the real field names are not known yet.

**Structure**
- New module `rosetta/library.py` (not in the plan's layout): thread-safe access to the store, up to
  4 pulls at once, and cards cached for 60 seconds.
- `GET /api/datasets?load=false` lists datasets without pulling, so the page draws at once.
- The badge says LIVE only when data arrives without the mock's test header.
- The page opens on the Data card tab while Ask is empty. `#card=<id>`, `#connector` and `?lang=el`
  in the address open a view directly, which may help when recording.
- No new dependencies. **No Phase 1 code changed**: the only edits to earlier files are the planted
  problems in `mock/datasets.py`, the context in `config/datasets.yaml` and the endpoints in
  `rosetta/main.py`.

## On the day, check each real card

1. Are the period and entity fields right? If not, set `roles.time` or `roles.entity`.
2. Greek yield: are there conversions? If not, set `fields.<name>.unit` to `stremma` or `kg/stremma`.
3. A false "No field for availability"? Add the real word to `any_of` (it may be Slovenian or Romanian).
4. Vehicle types show as "codes not explained" until you add confirmed `codes`.

## Left to do

- Phases 3, 4 and 6, and the rest of Phase 5: Ask, Side by side, For data owners, `/readyz`,
  `/api/refresh`.
- The Slovenian, Romanian and Greek interface strings are drafts.
- Quality messages, dataset titles and caveats are in English in every language.

## Known limits

- In the Connector log, datasets that share one data address all show as `/public`, so a line does
  not say which dataset it was.
- If a sandbox dataset hangs, the first status load can take a while; the names appear straight away.
- A synthetic window that includes the autumn clock change shows extra duplicates in the traffic
  counts, because that CSV writes local times without an offset. It does not affect today's window.
- From reading the code, not observed: `mock/connector.py` (its row cache) and the agreement cache in
  `rosetta/connector/edc.py` have very narrow race windows under parallel requests. I left both, as
  no test exposes them.
- Replay mode with no snapshot gives the terse reason "FileNotFoundError".
