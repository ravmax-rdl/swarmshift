# Swarmshift API, as Render builds it from render.yaml (context: the repository root).
# Run it locally with:
#   docker build -f deploy/api/Dockerfile -t swarmshift-api .
#   docker run -p 10000:10000 swarmshift-api
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

# LightGBM's wheel links the system OpenMP runtime, which the slim image leaves out.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1
WORKDIR /app

COPY pyproject.toml uv.lock .python-version ./
COPY src ./src
COPY data ./data
# The trained models and models.json (spec §5.7): runs use the kept ones by default.
COPY models ./models
RUN uv sync --locked --no-dev

# Precompute a run so the API has something to serve the moment it wakes. The code stays
# root-owned and read-only; the server runs as `app`, which owns only runs/, where the
# API writes each new run's log.
RUN useradd --uid 1000 --create-home app \
    && .venv/bin/swarmshift run --scenario data/scenarios/tiny.yaml --seed 0 -o runs/tiny-fifo-0.json.gz \
    && chown -R app:app runs
USER app

# Render passes the port in $PORT (10000 unless set otherwise).
ENV PORT=10000
EXPOSE 10000
CMD ["sh", "-c", "exec .venv/bin/swarmshift serve --runs runs --host 0.0.0.0 --port \"$PORT\""]
