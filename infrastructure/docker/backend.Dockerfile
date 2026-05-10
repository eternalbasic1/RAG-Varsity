FROM python:3.11-slim

WORKDIR /app
COPY packages/shared-contracts /app/packages/shared-contracts
COPY packages/shared-utils /app/packages/shared-utils
COPY services/backend-api /app/services/backend-api

RUN pip install --no-cache-dir \
    -e /app/packages/shared-contracts \
    -e /app/packages/shared-utils \
    -e /app/services/backend-api

EXPOSE 8000
CMD ["uvicorn", "backend.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
