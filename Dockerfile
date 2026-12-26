FROM python:3.12.6-slim
WORKDIR /bench
COPY requirements.lock .
RUN apt-get update && apt-get install -y --no-install-recommends gcc pkg-config default-libmysqlclient-dev libc6-dev && pip install -r requirements.lock
