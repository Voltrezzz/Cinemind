FROM node:22-bookworm-slim AS frontend-build
WORKDIR /build
COPY frontend/package.json frontend/
RUN npm --prefix frontend install --no-audit --no-fund
COPY frontend/ frontend/
COPY web/ web/
COPY docs/static/catalog.json docs/static/catalog.json
RUN npm --prefix frontend run build

FROM python:3.12-slim-bookworm AS runtime
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    DATABASE_URL=sqlite:///data/cinemind.db
WORKDIR /app
COPY pyproject.toml ./
COPY cinemind/ cinemind/
RUN pip install --no-cache-dir '.[postgres]' \
    && groupadd --system cinemind \
    && useradd --system --gid cinemind --no-create-home cinemind \
    && mkdir /app/data \
    && chown cinemind:cinemind /app/data
COPY web/ web/
COPY --from=frontend-build /build/frontend/dist frontend/dist
USER cinemind
EXPOSE 8000
VOLUME ["/app/data"]
HEALTHCHECK --interval=20s --timeout=5s --start-period=15s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=3).close()"]
CMD ["python", "-m", "uvicorn", "cinemind.api:app", "--host", "0.0.0.0", "--port", "8000", "--no-proxy-headers"]
