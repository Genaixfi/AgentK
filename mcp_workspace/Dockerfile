FROM python:3.11-slim
WORKDIR /app
COPY uno_mcp_server.py /app/
RUN mkdir -p /app/data
ENV CONTROLLER_DB_PATH=/app/data/controller.db
EXPOSE 8080
CMD ["python", "uno_mcp_server.py"]
