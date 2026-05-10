FROM python:3.11-slim

WORKDIR /app
COPY packages/shared-contracts /app/packages/shared-contracts
COPY packages/shared-utils /app/packages/shared-utils
COPY services/retrieval-service /app/services/retrieval-service

RUN pip install --no-cache-dir \
    -e /app/packages/shared-contracts \
    -e /app/packages/shared-utils \
    -e /app/services/retrieval-service

EXPOSE 8002
CMD ["uvicorn", "retrieval.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8002"]
