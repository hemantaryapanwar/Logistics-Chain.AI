# Streamlit dispatch console + agent. SQL Server runs as a separate compose service.
FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1

# Microsoft ODBC Driver 18 (required by pyodbc / Scripts/db.py)
RUN apt-get update \
 && apt-get install -y --no-install-recommends curl gnupg ca-certificates \
 && curl -fsSL https://packages.microsoft.com/keys/microsoft.asc | gpg --dearmor -o /usr/share/keyrings/microsoft-prod.gpg \
 && curl -fsSL https://packages.microsoft.com/config/debian/12/prod.list -o /etc/apt/sources.list.d/mssql-release.list \
 && apt-get update \
 && ACCEPT_EULA=Y apt-get install -y --no-install-recommends msodbcsql18 unixodbc \
 && apt-get purge -y gnupg && apt-get autoremove -y && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# CPU-only torch first, so the requirements install does not pull the multi-GB CUDA build.
COPY requirements.txt .
RUN pip install "torch==$(grep -E '^torch==' requirements.txt | cut -d= -f3)" --index-url https://download.pytorch.org/whl/cpu \
 && pip install -r requirements.txt

COPY . .

EXPOSE 8501
HEALTHCHECK --interval=30s --timeout=5s --start-period=180s \
  CMD curl -fs "http://localhost:8501/${STREAMLIT_SERVER_BASE_URL_PATH:+$STREAMLIT_SERVER_BASE_URL_PATH/}_stcore/health" || exit 1
# Scripts/warmup_app.py runs in the background and opens one session as soon as the server
# is healthy, so the agent and embedding model are loaded before the first real visitor.
# exec keeps Streamlit as the main process, so it receives docker stop signals directly.
CMD ["sh", "-c", "python Scripts/warmup_app.py & exec streamlit run src/ui.py --server.address=0.0.0.0 --server.port=8501"]
