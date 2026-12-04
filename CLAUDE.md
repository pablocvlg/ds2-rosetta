# CLAUDE.md: Rosetta (DS2 hackathon)

## What this project is

Rosetta is a web agent that makes the real pilot data of the three DS2 pilots understandable to the people who need it:

- Greece, Precision Agriculture: farmers and agronomists
- Slovenia, Green Deal, Murska Sobota: city officers and residents
- Romania, City Scape, Cluj-Napoca: commuters and city officers
- plus data consumers ("what is in this dataset, can I trust it?") and data owners ("how was my data used?")

It answers in English, Slovenian, Romanian or Greek. This is a new project built from scratch. **The build plan is docs/PLAN.md: read it before any task.**

Event: DS2 hackathon "Make the Pilot Data Make Sense", Friday 4 December 2026, 10:00 to 17:30 CET. Code freeze at 16:15. The jury scores a 4-minute video. The organisers deploy the uploaded chart later, unattended, so the agent must run without anyone fixing it.

## Rules that must never break

1. **Code computes every number; the LLM only words the facts it is given.** The guard rejects any answer containing a number that is not in the facts, and the template text is used instead. Unit conversions, comparisons and rankings are computed in code and put in the facts; never leave arithmetic to the LLM.
2. **Data comes through the DS2 Connector APIs.** Saved snapshots are an emergency fallback only and are labelled as such in the UI and in answers.
3. **Synthetic or mock data is always labelled TEST DATA** in the UI and in answers.
4. **The app must start and answer with no LLM key** (template mode) **and with any dataset unavailable** (shown as unavailable, never a crash).
5. **Secrets stay out of Git and out of this conversation.** Keys live only in .env, which is git-ignored and blocked from reading in .claude/settings.json. The agent's key is ROSETTA_LLM_API_KEY. Never create, set or write ANTHROPIC_API_KEY anywhere: it would switch Claude Code itself to API billing.
6. **Tests never call real APIs.** Tests force template mode, clear ROSETTA_LLM_API_KEY and block network access. The real-LLM checks (rosetta/agent/llm_check.py, rosetta/agent/eval.py) run only when Pablo asks.
7. **Explain, don't warn:** no alerts, notifications or background monitors.
8. **British English** in all UI text, docs and English answers.
9. **Causes are "most consistent with", never certain.** When the data cannot support an answer, the agent says so. Unknown codes and units are never guessed.

## Environment

- Windows with WSL 2 (Ubuntu 24.04). Project at ~/ds2-rosetta. Python 3.12 virtual environment in .venv: `source .venv/bin/activate`.
- Install: `.venv/bin/python -m pip install -r requirements-dev.txt`.
- Tests: `.venv/bin/python -m pytest -q`. All must pass before every commit.
- Run the agent: `uvicorn rosetta.main:app --port 8080 --env-file .env`, then http://localhost:8080 in the Windows browser.
- Mock DS2 Connector: `uvicorn mock.connector:app --port 19193`. Agent against it: `ROSETTA_MODE=live` and `ROSETTA_EDC_MANAGEMENT_URL=http://localhost:19193/api/management` in .env.
- Containers: `docker compose up --build` (mock Connector plus agent).
- Git: commit after each phase, then `git push` (private repository on GitHub).

## Conventions

- Use the project's .venv for everything (`.venv/bin/python -m pip ...`, `.venv/bin/python -m pytest -q`). Never use a global pip or `--break-system-packages`.
- Dependencies are pinned exactly (`==`) to versions pip actually installed.
- rosetta/config.py reads environment variables only and never opens .env. The app gets .env through `uvicorn ... --env-file .env`; CLI commands load it in their entry point only; tests never load it.
- Tests block connect() on IPv4 and IPv6 sockets, 127.0.0.1 included. Run the mock Connector in-process through an injected HTTP client, never on a port.
- /healthz only says the process is up. In web/, use relative URLs (styles.css, app.js, api/...), never a leading slash.

## Planned layout (docs/PLAN.md section 3 has the details)

- rosetta/: the agent (config, Connector client, dataset registry, store, parsing, data cards, insights, agent loop, guard, usage log, FastAPI app)
- web/: single-page UI (plain HTML, CSS, JavaScript; no build step)
- mock/: mock DS2 Connector and synthetic datasets for all 15 pilot datasets
- config/datasets.yaml: the dataset registry and context pack
- tests/: pytest suite and question_bank.yaml
- deploy/: CONT chart for DS2 (based on ds2modulebase5)

## How to work

- One phase of docs/PLAN.md at a time. Show a short plan first and wait for approval.
- Small, focused changes. Don't build what the current phase doesn't need.
- Every feature gets tests. Run the whole suite before committing. Commit as "Phase N: <summary>".
- Only the dependencies listed in docs/PLAN.md section 3. Ask before adding any other. Geometry (point in polygon, distances) in plain Python.
- Ask before deleting files. If the plan is unclear or wrong, say so instead of guessing.
- On the day, when real data arrives: change config/datasets.yaml before changing code.
