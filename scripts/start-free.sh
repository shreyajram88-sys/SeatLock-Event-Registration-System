#!/bin/sh
# Start command for a single free instance: migrations, email worker and web server.
set -e

python manage.py migrate --noinput

# The worker shares the instance. Restart it if it ever stops.
(
    while true; do
        celery -A config worker -B --concurrency=1 \
            --schedule /tmp/celerybeat-schedule --loglevel=info || true
        sleep 5
    done
) &

exec gunicorn config.wsgi
