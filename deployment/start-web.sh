#!/bin/sh
set -eu

python manage.py migrate --noinput
python manage.py collectstatic --noinput

# Single-service Render deployment. Dedicated Celery deployments use their own scheduler.
if [ -n "${RENDER_EXTERNAL_HOSTNAME:-}" ] && [ "${RENDER_REMINDER_WATCH:-1}" = "1" ]; then
    python manage.py reconcile_reminders --watch &
fi

exec gunicorn config.wsgi:application --bind "0.0.0.0:${PORT:-8000}" --workers 1 --threads 4 --timeout 90 --error-logfile -
