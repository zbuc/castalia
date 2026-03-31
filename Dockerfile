# Multi-stage build for smaller image size
FROM python:3.11-slim AS builder

# Install build dependencies
RUN apt-get update && apt-get install -y \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Create virtual environment
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Copy requirements and install dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Final stage
FROM python:3.11-slim

# Install runtime dependencies (including curl for healthcheck)
RUN apt-get update && apt-get install -y \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Copy AWS Lambda Web Adapter
COPY --from=public.ecr.aws/awsguru/aws-lambda-adapter:0.8.4 /lambda-adapter /opt/extensions/lambda-adapter

# Copy virtual environment from builder
COPY --from=builder /opt/venv /opt/venv

# Set up app directory
WORKDIR /app

# Copy application code
COPY src/ ./src/
COPY web/ ./web/
COPY sync_handler.py ./

# Create output directory for SQLite database
RUN mkdir -p /app/output && chmod 777 /app/output

# Environment variables
ENV PATH="/opt/venv/bin:$PATH"
ENV PYTHONUNBUFFERED=1
ENV FLASK_APP=web/triage_ui.py

# AWS Lambda Web Adapter configuration
# Tells the adapter where the web server is running
ENV AWS_LWA_PORT=6500
ENV AWS_LWA_READINESS_CHECK_PATH=/

# Default CMD: Start Flask with Gunicorn (production WSGI server)
CMD ["gunicorn", "-w", "1", "-b", "0.0.0.0:6500", "--access-logfile", "-", "--error-logfile", "-", "web.triage_ui:app"]
