# The image of the demo environment (docs/spec.md, section 11, and docs/adr/0020). It holds the
# fictional profile only; .dockerignore lets nothing else of the repository in.
FROM ghcr.io/astral-sh/uv:0.14.0 AS uv

FROM python:3.12-slim-bookworm AS build
COPY --from=uv /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_PYTHON_DOWNLOADS=never UV_COMPILE_BYTECODE=1
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --locked --no-dev --extra demo --no-install-project
COPY src ./src
RUN uv sync --locked --no-dev --extra demo

# The embedding model is part of the image (1.1 GB), so that a task starts without downloading it.
FROM build AS model
ENV FASTEMBED_CACHE_PATH=/opt/models
RUN .venv/bin/python -c "from copilot.retrieval import LocalEmbedder; LocalEmbedder().embed_documents(['warm up'])"

FROM python:3.12-slim-bookworm
WORKDIR /app
RUN useradd --system --uid 10001 --no-create-home app
COPY --from=model /opt/models /opt/models
COPY --from=build /app /app
COPY data/sample ./data/sample
COPY infra/entrypoint.sh ./
# Where the CLI and the server write: the CVs and the spend ledger.
RUN install -d -o app private
USER app
ENV PATH=/app/.venv/bin:$PATH \
    FASTEMBED_CACHE_PATH=/opt/models \
    HF_HUB_OFFLINE=1 \
    PYTHONUNBUFFERED=1
EXPOSE 8000
ENTRYPOINT ["sh", "entrypoint.sh"]
