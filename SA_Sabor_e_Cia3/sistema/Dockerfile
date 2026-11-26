FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Garante finais de linha Unix mesmo quando o projeto vem do Windows.
RUN sed -i 's/\r$//' docker/entrypoint.sh \
    && SECRET_KEY=build POSTGRES_DB=build POSTGRES_USER=build POSTGRES_PASSWORD=build DB_HOST=build \
       python manage.py collectstatic --noinput \
    && useradd --uid 1000 --create-home app \
    && mkdir -p media \
    && chown -R app:app /app

USER app

EXPOSE 8000

ENTRYPOINT ["sh", "/app/docker/entrypoint.sh"]
