# Swarmshift API on a Hugging Face Docker Space. Built from the bundle that
# scripts/deploy_space.py assembles. The Space runs the container as uid 1000, so the
# code stays root-owned and read-only, and only runs/ is handed to uid 1000: the API
# writes each new run's log there.
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1
WORKDIR /app

COPY pyproject.toml uv.lock .python-version ./
COPY src ./src
COPY data ./data
# The trained models and models.json (spec §5.7): runs use the kept ones by default.
COPY models ./models
RUN uv sync --locked --no-dev

# Precompute a run so the API has something to serve the moment it wakes.
RUN .venv/bin/swarmshift run --scenario data/scenarios/tiny.yaml --seed 0 -o runs/tiny-fifo-0.json.gz \
    && chown -R 1000:1000 runs

EXPOSE 7860
CMD [".venv/bin/swarmshift", "serve", "--runs", "runs", "--host", "0.0.0.0", "--port", "7860"]
