# Dagster webserver Dockerfile
FROM python:3.11-slim

WORKDIR /opt/dagster

# Install system dependencies
RUN apt-get update && apt-get install -y \
    git \
    && rm -rf /var/lib/apt/lists/*

# Copy package files first for better caching
COPY pyproject.toml .
COPY src/ ./src/

# Install the package with dagster extras
RUN pip install --no-cache-dir -e ".[dagster,modal]"

# Copy Dagster configuration
COPY dagster.yaml .
COPY workspace.yaml .

# Create logs directory
RUN mkdir -p /opt/dagster/logs

# Set environment variables
ENV DAGSTER_HOME=/opt/dagster

# Expose port for webserver
EXPOSE 3000

# Default command runs the webserver
CMD ["dagster-webserver", "-h", "0.0.0.0", "-p", "3000", "-w", "workspace.yaml"]
