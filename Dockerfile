# docker build --build-arg SERVICE=classify -t moderator-classify:0.2 .
FROM python:3.12-slim

ARG SERVICE
ENV SERVICE=${SERVICE}

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY moderator moderator

EXPOSE 8000
CMD ["sh", "-c", "exec uvicorn moderator.${SERVICE}:app --host 0.0.0.0 --port 8000"]
