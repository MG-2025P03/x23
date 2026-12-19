FROM python:3.12-slim
WORKDIR /app
COPY services/brain/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY services/brain/ ./services/brain/
COPY shared/ ./shared/
CMD ["python", "-m", "services.brain.main"]
