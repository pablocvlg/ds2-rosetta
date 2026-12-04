# Rosetta: one image for the agent, and for the mock Connector in docker-compose.yml.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    ROSETTA_DATA_DIR=/app/data

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir --disable-pip-version-check -r requirements.txt

# Only what the app needs. mock/ is here because synthetic mode uses mock/datasets.py.
COPY rosetta/ rosetta/
COPY web/ web/
COPY config/ config/
COPY mock/ mock/

# The code stays root's and read-only; the data directory belongs to the app user.
# A numeric USER lets Kubernetes check that the container does not run as root.
RUN chmod -R a+rX /app \
    && useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin rosetta \
    && mkdir -p "$ROSETTA_DATA_DIR" \
    && chown rosetta:rosetta "$ROSETTA_DATA_DIR"
USER 10001

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/healthz', timeout=4)"]

CMD ["uvicorn", "rosetta.main:app", "--host", "0.0.0.0", "--port", "8080"]
