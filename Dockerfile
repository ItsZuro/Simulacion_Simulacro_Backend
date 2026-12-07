FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1
WORKDIR /app

COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt \
    && groupadd --system appuser \
    && useradd --system --gid appuser --no-create-home appuser

COPY app ./app
COPY alembic ./alembic
COPY alembic.ini .
COPY docker/start.sh ./docker/start.sh
RUN sed -i 's/\r$//' ./docker/start.sh \
    && chmod +x ./docker/start.sh \
    && sh -n ./docker/start.sh
USER appuser
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:'+os.getenv('PORT','8000')+'/health', timeout=4)"

CMD ["sh", "./docker/start.sh"]
