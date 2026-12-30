# Hardened production-ready image running as a non-root user with Gunicorn.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends default-mysql-client \
    && rm -rf /var/lib/apt/lists/* \
    && addgroup --system appgroup \
    && adduser --system --ingroup appgroup --no-create-home appuser

COPY requirements.txt .
RUN pip install --no-cache-dir --upgrade pip \
    && pip install --no-cache-dir -r requirements.txt

COPY --chown=appuser:appgroup . .

RUN mkdir -p /app/logs /app/backups /app/exports /app/media /app/staticfiles \
    && chown -R appuser:appgroup /app/logs /app/backups /app/exports /app/media /app/staticfiles \
    && chmod 700 /app/backups

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import socket; s=socket.create_connection(('127.0.0.1', 8000), 3); s.close()" || exit 1

CMD ["sh", "-c", "gunicorn jasbee_classes.wsgi:application --bind 0.0.0.0:${PORT} --workers 2 --threads 4 --access-logfile - --error-logfile -"]
