# Local development image: runs with auto-reload and includes dev dependencies.
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /usr/local/bin/uv

ENV UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN useradd --create-home app
WORKDIR /app
RUN chown app:app /app

# Dependencies are installed first so source changes do not invalidate the layer.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-cache

COPY --chown=app:app . .
USER app

EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
