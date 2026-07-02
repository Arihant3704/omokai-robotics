# Omokai Robotics — Mission Control Dockerfile
# Multi-stage build for portability.
# Stage 1: Install Python deps
# Stage 2: Runtime with minimal footprint
# syntax=docker/dockerfile:1
FROM python:3.10-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DEBIAN_FRONTEND=noninteractive

WORKDIR /app

# System deps
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    git \
    && rm -rf /var/lib/apt/lists/*

# Python deps
RUN pip install --no-cache-dir torch torchvision --index-url https://download.pytorch.org/whl/cpu

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN pip install --no-cache-dir --no-deps mavsdk==3.15.3
RUN pip install --no-cache-dir -U "protobuf>=6.31.1"

# Copy source — all modules needed at runtime
COPY mission_control/ ./mission_control/
COPY formation/       ./formation/
COPY detector/        ./detector/

# Default entrypoint — can override via docker compose command
WORKDIR /app/mission_control
ENV PYTHONPATH=/app
ENTRYPOINT ["python", "cli.py"]
CMD ["--help"]
