FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    STREAMLIT_SERVER_HEADLESS=true \
    STREAMLIT_SERVER_ADDRESS=0.0.0.0 \
    STREAMLIT_SERVER_PORT=8501 \
    STREAMLIT_BROWSER_GATHER_USAGE_STATS=false \
    NOVA_DATABASE_PATH=/data/nova.sqlite3

WORKDIR /app

RUN groupadd --system --gid 10001 nova \
    && useradd --system --uid 10001 --gid nova --create-home nova \
    && mkdir -p /data \
    && chown nova:nova /data

COPY requirements.txt ./requirements.txt
RUN python -m pip install --no-cache-dir -r requirements.txt

COPY --chown=nova:nova app.py config.py ./
COPY --chown=nova:nova agent/ ./agent/
COPY --chown=nova:nova database/ ./database/
COPY --chown=nova:nova .streamlit/config.toml ./.streamlit/config.toml

USER nova

EXPOSE 8501

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8501/_stcore/health', timeout=3)"]

CMD ["streamlit", "run", "app.py", "--server.address=0.0.0.0", "--server.port=8501", "--server.headless=true"]
