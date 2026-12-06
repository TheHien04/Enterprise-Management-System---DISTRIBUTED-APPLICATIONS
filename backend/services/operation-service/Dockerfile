FROM python:3.11-slim

WORKDIR /app
RUN python -m pip install --no-cache-dir --upgrade 'pip>=26.2'

COPY backend/constraints-py311.txt /tmp/constraints-py311.txt
COPY backend/services/operation-service/requirements.txt .
COPY backend/libs/udpt_common/requirements.txt /tmp/udpt-common-requirements.txt
RUN pip install --no-cache-dir -c /tmp/constraints-py311.txt -r requirements.txt -r /tmp/udpt-common-requirements.txt
COPY backend/libs/udpt_common /libs/udpt_common
RUN pip install --no-cache-dir --no-deps /libs/udpt_common

COPY backend/services/operation-service/app ./app
COPY backend/services/operation-service/migrations ./migrations
COPY backend/services/operation-service/scripts ./scripts
COPY data/processed/logistics_locations.csv /data/logistics_locations.csv
COPY data/processed/logistics_locations.metadata.json /data/logistics_locations.metadata.json

ENV PYTHONPATH=/app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER 10001:10001
EXPOSE 8003

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8003"]
