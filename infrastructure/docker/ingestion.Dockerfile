FROM python:3.11-slim

RUN apt-get update && apt-get install -y \
    tesseract-ocr ghostscript libgl1-mesa-glx \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY packages/shared-contracts /app/packages/shared-contracts
COPY packages/shared-utils /app/packages/shared-utils
COPY services/ingestion-service /app/services/ingestion-service

RUN pip install --no-cache-dir \
    -e /app/packages/shared-contracts \
    -e /app/packages/shared-utils \
    -e /app/services/ingestion-service

EXPOSE 8001
CMD ["uvicorn", "ingestion.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8001"]
