# One image for everything: the web app and API, the worker, the daily reminder and the migration.
ARG NODE=node:22-bookworm-slim
ARG PYTHON=python:3.12-slim-bookworm

FROM ${NODE} AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web ./
RUN npx vite build

FROM ${PYTHON}
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/app/src PATH=/opt/venv/bin:$PATH WEB=/app/web
COPY requirements.txt /tmp/requirements.txt
RUN python3 -m venv /opt/venv && pip install --no-cache-dir -r /tmp/requirements.txt
WORKDIR /app
COPY src ./src
COPY scripts/mail_stub.py ./scripts/
COPY --from=web /web/dist ./web
USER 10001
EXPOSE 8000
CMD ["python", "-m", "renewal_desk", "serve", "--host", "0.0.0.0"]
