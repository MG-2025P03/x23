FROM python:3.12-slim
WORKDIR /app
COPY services/executor/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY services/executor/ ./services/executor/
COPY shared/ ./shared/
CMD ["python", "-m", "services.executor.main"]