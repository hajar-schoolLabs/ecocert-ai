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
RUN pip install --no-cache-dir -r ${REQUIREMENTS_FILE}

# App code
COPY . .

# Expose FastAPI port
EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]