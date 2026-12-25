FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# installed before copying the code , so code changes don't reinstall everything
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# run as a normal user , /data holds the uploaded files
RUN useradd --create-home app && mkdir /data && chown app:app /data
USER app

ENV MEDIA_ROOT=/data/media \
    PRIVATE_MEDIA_ROOT=/data/private_media

EXPOSE 8000

CMD ["sh", "-c", "python manage.py migrate --noinput && exec daphne -b 0.0.0.0 -p 8000 config.asgi:application"]
