FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=10000

WORKDIR /app

COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt

COPY . .

RUN DJANGO_SECRET_KEY=build-only-placeholder RENDER=false \
    python manage.py collectstatic --no-input \
    && mkdir -p /app/media \
    && useradd --system --create-home app \
    && chown app:app /app/media

USER app

EXPOSE 10000

ENTRYPOINT ["sh", "/app/docker-entrypoint.sh"]
CMD ["gunicorn", "config.wsgi:application"]
