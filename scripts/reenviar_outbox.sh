#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

exec docker compose -f docker-compose-dev.yml exec -T celery-worker \
    python manage.py reenviar_outbox "$@"
