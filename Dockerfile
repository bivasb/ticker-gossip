# Build either agent for AgentCore later. Keep .env out of the build context.
FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml .
COPY ticker_gossip ./ticker_gossip
RUN pip install --no-cache-dir .
ENV PYTHONUNBUFFERED=1
ENV AGENT_NAME=watchlist
EXPOSE 9000
CMD ["sh", "-c", "exec python -m ticker_gossip.server ${AGENT_NAME} --host 0.0.0.0 --port 9000"]
