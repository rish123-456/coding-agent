# Image used by --sandbox docker. Build once:
#   docker build -t coding-agent-sandbox -f sandbox.Dockerfile .
FROM python:3.11-slim
RUN pip install --no-cache-dir pytest
RUN useradd -m agent
USER agent
WORKDIR /workspace
