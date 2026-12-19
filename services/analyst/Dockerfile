FROM python:3.12-slim
WORKDIR /app
COPY services/analyst/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY services/analyst/ ./services/analyst/
COPY shared/ ./shared/
CMD ["python", "-m", "services.analyst.main"]