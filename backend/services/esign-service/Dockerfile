FROM python:3.11-slim

WORKDIR /app
RUN python -m pip install --no-cache-dir --upgrade 'pip>=26.2'

COPY backend/libs/udpt_common /libs/udpt_common
RUN pip install --no-cache-dir /libs/udpt_common

COPY backend/services/esign-service/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/services/esign-service/app ./app
COPY backend/services/esign-service/migrations ./migrations

ENV PYTHONPATH=/app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER 10001:10001
EXPOSE 8008

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8008"]
