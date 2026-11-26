#!/bin/sh
set -e

echo "==> Aplicando migrations no PostgreSQL (${DB_HOST}:${DB_PORT})"
python manage.py migrate --noinput

if [ "${SEED_DEMO:-false}" = "true" ]; then
    echo "==> Carregando dados demonstrativos (somente se ainda não existirem)"
    python manage.py carregar_demo
fi

echo "==> Iniciando Gunicorn na porta 8000"
exec gunicorn config.wsgi:application \
    --bind 0.0.0.0:8000 \
    --workers "${GUNICORN_WORKERS:-3}" \
    --timeout 60 \
    --access-logfile - \
    --error-logfile -
