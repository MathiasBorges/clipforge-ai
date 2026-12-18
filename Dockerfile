FROM python:3.12-slim

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --shell /bin/bash appuser

COPY requirements.txt pyproject.toml config.yaml ./
RUN pip install --no-cache-dir -r requirements.txt

COPY src ./src
COPY tests ./tests
RUN pip install --no-cache-dir --no-deps -e .

RUN mkdir -p /app/data /app/output && chown -R appuser:appuser /app
USER appuser

ENV CLIPFORGE_DB_PATH=/app/data/clipforge.db
ENV PYTHONUNBUFFERED=1

ENTRYPOINT ["clipforge"]
CMD ["--help"]
