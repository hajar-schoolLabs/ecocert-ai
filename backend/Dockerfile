FROM python:3.11-slim

WORKDIR /app

# System deps for pdfplumber + bcrypt
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential libffi-dev curl \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Python deps. Use requirements-ai.txt for the optional AI image.
ARG REQUIREMENTS_FILE=requirements.txt
COPY requirements.txt requirements-ai.txt ./
# Package downloads can be slow on some networks. Give pip more time and retry
# transient failures so a temporary PyPI timeout does not fail the image build.
RUN pip install --no-cache-dir --timeout 120 --retries 5 -r ${REQUIREMENTS_FILE}

# App code
COPY . .

# Expose FastAPI port
EXPOSE 8000

# Old start command, kept for reference: it did not run the migrations.
# CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

# Apply the Alembic migrations first, then start the API. If a migration fails,
# the API does not start, so the error is visible in "docker compose logs backend".
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]