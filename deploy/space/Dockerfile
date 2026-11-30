# Swarmshift API on a Hugging Face Docker Space. Built from the bundle that
# scripts/deploy_space.py assembles; the Space runs it as uid 1000, read-only here.
FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1
WORKDIR /app

COPY pyproject.toml uv.lock .python-version ./
COPY src ./src
COPY data ./data
RUN uv sync --locked --no-dev

# Precompute a run so the API has something to serve the moment it wakes.
RUN .venv/bin/swarmshift run --scenario data/scenarios/tiny.yaml --seed 0 -o runs/tiny-fifo-0.json.gz

EXPOSE 7860
CMD [".venv/bin/swarmshift", "serve", "--runs", "runs", "--host", "0.0.0.0", "--port", "7860"]
