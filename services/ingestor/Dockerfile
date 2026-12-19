FROM python:3.12-slim
# Install system dependencies required for postgres (psycopg2)

RUN apt-get update && apt-get install -y libpq-dev gcc && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY services/ingestor/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

COPY services/ingestor/ ./services/ingestor/
COPY shared/ ./shared/
CMD ["python", "-m", "services.ingestor.main"]