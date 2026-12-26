FROM python:3.12-slim

WORKDIR /build
COPY pyproject.toml ./
COPY src ./src
RUN pip install --no-cache-dir .
RUN useradd --uid 10001 --create-home sandbox
USER 10001:10001
WORKDIR /work
