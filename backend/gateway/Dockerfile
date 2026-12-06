FROM python:3.11-slim

WORKDIR /app
RUN python -m pip install --no-cache-dir --upgrade 'pip>=26.2'

COPY backend/constraints-py311.txt /tmp/constraints-py311.txt
COPY backend/gateway/requirements.txt .
COPY backend/libs/udpt_common/requirements.txt /tmp/udpt-common-requirements.txt
RUN pip install --no-cache-dir -c /tmp/constraints-py311.txt -r requirements.txt -r /tmp/udpt-common-requirements.txt
COPY backend/libs/udpt_common /libs/udpt_common
RUN pip install --no-cache-dir --no-deps /libs/udpt_common

COPY backend/gateway/app ./app

ENV PYTHONPATH=/app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
USER 10001:10001
EXPOSE 8080

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8080"]
