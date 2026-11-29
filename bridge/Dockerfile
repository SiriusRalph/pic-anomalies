FROM python:3.11-slim
WORKDIR /app
RUN pip install --no-cache-dir kafka-python-ng requests
COPY kafka_to_api.py .
CMD ["python", "-u", "kafka_to_api.py"]
