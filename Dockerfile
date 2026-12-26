FROM node:22-bookworm-slim AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -m genie && mkdir /state && chown genie /state
COPY backend/ backend/
COPY data/ data/
COPY --from=web /web/dist/ frontend/dist/
USER genie
ENV TWIGGY_DB=/state/twiggy.sqlite3 PORT=8000
EXPOSE 8000
CMD ["sh","-c","export TWIGGY_MCP_URL=http://127.0.0.1:$PORT/mcp && exec python -m uvicorn backend.main:app --host 0.0.0.0 --port $PORT"]
