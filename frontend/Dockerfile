FROM python:3.11-slim

WORKDIR /app

# Serve the static frontend during development.
COPY . .

EXPOSE 8080

CMD ["python", "-m", "http.server", "8080"]