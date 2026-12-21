#!/bin/bash
source venv/bin/activate
python manage.py migrate --noinput
if [[ -v PROD && "$PROD" == "true" ]]; then
    echo "Running in production mode"
    python manage.py collectstatic --noinput
    # Fails harmlessly if the superuser already exists.
    python manage.py createsuperuser --noinput || true
    exec python -m gunicorn teleceptor.wsgi:application --bind 0.0.0.0:$DJANGO_PORT --workers 4
else
    echo "Running in development mode"
    exec "$@"
fi
