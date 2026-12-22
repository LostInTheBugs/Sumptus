FROM python:3.12-slim

ARG PORT=8020
ENV PORT=$PORT
ENV DB_PATH=/data/sumptus.db
ENV PYTHONUNBUFFERED=1
ENV SUMPTUS_DEPLOY=docker

WORKDIR /app

COPY backend/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY backend/app ./app
COPY VERSION .

EXPOSE $PORT

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"]
