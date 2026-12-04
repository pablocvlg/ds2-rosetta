# Rosetta: DS2 pilot data, explained

A web agent that makes the data of the three DS2 pilots understandable: precision agriculture in
Greece, air and traffic in Murska Sobota (Slovenia), and mobility and air in Cluj-Napoca (Romania).
It answers in English, Slovenian, Romanian or Greek. Code computes every number; a language model,
if one is configured, only words the facts it is given. The build plan is [docs/PLAN.md](docs/PLAN.md).

## Run locally

With no settings at all the app uses **synthetic TEST DATA** and answers from templates (no key).

### Python 3.12

```
python3.12 -m venv .venv
source .venv/bin/activate
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest -q
uvicorn rosetta.main:app --port 8080
```

Open http://localhost:8080. To change settings, copy `.env.example` to `.env`, fill it in and add
`--env-file .env` to the `uvicorn` command. Never commit `.env`.

### Against the mock DS2 Connector

In one terminal run `uvicorn mock.connector:app --port 19193`. In `.env` set `ROSETTA_MODE=live`
and `ROSETTA_EDC_MANAGEMENT_URL=http://localhost:19193/api/management`, then start the agent with
`--env-file .env`. The mock's data is labelled TEST DATA.

### Docker

```
docker compose up --build      # mock Connector plus agent, live mode, TEST DATA

docker build -t rosetta:local .
docker run --rm -p 8080:8080 rosetta:local      # synthetic TEST DATA
```

Compose passes no LLM key to the containers, so answers come from the templates.

## Settings

Every setting is an environment variable. [.env.example](.env.example) lists them all with comments.

| Variable | Meaning |
|---|---|
| `ROSETTA_MODE` | `synthetic` (default), `live` (through a Connector) or `replay` (saved snapshots, emergency only) |
| `ROSETTA_EDC_MANAGEMENT_URL` | Connector management API base, e.g. `https://<host>/api/management` |
| `ROSETTA_EDC_API_KEY`, `ROSETTA_EDC_API_KEY_HEADER` | Management API key and its header, if needed |
| `ROSETTA_LLM_PROVIDER`, `ROSETTA_LLM_API_KEY` | `anthropic` plus a key for model-worded answers; otherwise templates |
| `ROSETTA_DEFAULT_LANG` | `en`, `sl`, `ro` or `el` |
| `ROSETTA_DATA_DIR` | Snapshots and the usage log (`/app/data` in the image) |
| `ROSETTA_USAGE_LOG_QUESTIONS` | `false` to keep question text out of the usage log |

## Configure datasets

Datasets are described in [config/datasets.yaml](config/datasets.yaml), not in code. Each entry has:

- `id`, `pilot` (`gr`, `si`, `ro`), `title`, `kind`, `default_lang`, `timezone`, `ttl_seconds`
- `access`: the asset id, and any data path, query parameters, paging and filters
- `roles`: which field is the time, entity, position or measure, where the guess is wrong
- `fields`, `relations`, `conversions`, `codes`, `caveats`: meanings and units, only confirmed ones

Check a change with:

```
python -m rosetta.ingest.fetch --list            # asset ids the Connector offers
python -m rosetta.ingest.fetch --dataset <id>    # pull one and save a sample
python -m rosetta.cards.show <id>                # its data card
```

These commands read `.env` themselves.
The registry is read when the app starts. The image contains a copy of `config/`, so rebuild it
after a change, or mount a file and point `ROSETTA_DATASETS_FILE` at it.

## Deploy

The image listens on port 8080, runs as user 10001 and writes only to `/app/data`.

```
docker build -t rosetta:local .
docker run -d -p 8080:8080 --env-file .env -v rosetta-data:/app/data rosetta:local
```

`docker run --env-file` takes values literally: write them without quotes.

- `/healthz`: the process is up (the image's health check).
- `/readyz`: the settings and the dataset registry can be read.
- `POST /api/refresh`: pulls every dataset again. A request within 60 s of the last refresh is
  ignored and answers `"refreshed": false`. It has no authentication.

Without a volume, snapshots and the usage log are lost with the container. The UI and the API have
no authentication, and the owner view shows recent questions: put access control in front of a
public deployment, or set `ROSETTA_USAGE_LOG_QUESTIONS=false`.

The Helm chart for DS2 (`deploy/cont/`) is not written yet.
