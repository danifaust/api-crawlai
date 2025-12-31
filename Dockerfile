FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1

WORKDIR /app

COPY pyproject.toml README.md /app/
COPY mycrawler /app/mycrawler

RUN pip install --no-cache-dir poetry \
    && poetry config virtualenvs.create false \
    && poetry install --only main \
    && python -m playwright install --with-deps chromium

ENTRYPOINT ["crawler"]
