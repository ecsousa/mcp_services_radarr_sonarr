# Stage 1: Build stage
FROM python:3.11-slim AS builder

WORKDIR /app

# Install build dependencies if needed
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Copy only requirements to leverage Docker cache
COPY requirements.txt .
RUN pip install --user --no-cache-dir -r requirements.txt

# Stage 2: Runtime stage
FROM python:3.11-slim

WORKDIR /app

# Copy installed packages from builder
COPY --from=builder /root/.local /root/.local
ENV PATH=/root/.local/bin:$PATH

# Copy the application source code
COPY . .

# Install the application in editable mode or just make sure it's in the path
RUN pip install --user --no-cache-dir -e .

# Create a directory for configuration persistence
RUN mkdir -p /app/config

# Environment variables
ENV PYTHONUNBUFFERED=1
ENV CONFIG_PATH=/app/config/config.json

# Expose the default MCP server port
EXPOSE 3000

# Run the application
ENTRYPOINT ["radarr-sonarr-mcp"]
CMD ["start", "--config", "/app/config/config.json"]
