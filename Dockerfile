
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PORT=8000

WORKDIR /app

COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN DJANGO_DEBUG=False DJANGO_SECRET_KEY=build-only-temporary-secret python manage.py collectstatic --noinput

EXPOSE 8000

CMD ["sh", "-c", "gunicorn smart_attendance.wsgi:application --bind 0.0.0.0:${PORT:-8000} --workers 2 --timeout 60"]
