# Build stage: frontend
FROM node:20-alpine AS frontend-build
WORKDIR /app/frontend
COPY frontend/package*.json ./
COPY frontend/tsconfig.json ./
COPY frontend/tsconfig.node.json ./
COPY frontend/vite.config.ts ./
COPY frontend/index.html ./
COPY frontend/public ./public
COPY frontend/src ./src
RUN npm ci && npm run build

# Final stage: backend + static frontend
FROM python:3.11-slim

# Install ffmpeg plus wget/curl for health checks and diagnostics
RUN apt-get update && \
    apt-get install -y --no-install-recommends ffmpeg wget curl && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy backend
COPY backend/ ./backend/

# Copy library seed files
COPY seed ./seed

# Copy built frontend
COPY --from=frontend-build /app/frontend/dist ./frontend/dist

# Install Python dependencies
RUN pip install --no-cache-dir -r backend/requirements.txt

ENV DATA_DIR=/app/data
ENV PYTHONPATH=/app/backend
ENV PYTHONUNBUFFERED=1

VOLUME ["/app/data"]

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=20s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/api/health || exit 1

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--app-dir", "/app/backend"]
