#!/bin/sh
set -eu

if [ "$#" -eq 0 ]; then
    set -- gunicorn config.wsgi:application
fi

if [ "$1" = "gunicorn" ]; then
    shift
    exec gunicorn "$@" \
        --bind "0.0.0.0:${PORT:-10000}" \
        --workers "${WEB_CONCURRENCY:-2}" \
        --timeout "${GUNICORN_TIMEOUT:-120}" \
        --access-logfile - \
        --error-logfile -
fi

exec "$@"
