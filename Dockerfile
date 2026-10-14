# Multi-stage or slim Python base image
FROM python:3.12-slim

# Set environment variables
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000

# Install system dependencies needed for psycopg2 and Pillow
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libpq-dev \
    libjpeg-dev \
    zlib1g-dev \
    curl \
    && rm -rf /var/lib/apt/lists/*

# Set work directory
WORKDIR /app

# Install Python dependencies
COPY requirements.txt /app/
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r requirements.txt

# Copy project files
COPY . /app/

# Create directory for persistent media and static files
RUN mkdir -p /app/staticfiles /app/media

# Collect static files (dummy secret key for build step)
RUN SECRET_KEY=build-dummy-key-for-collectstatic-only \
    DEBUG=False \
    DB_ENGINE=sqlite3 \
    python manage.py collectstatic --no-input

# Expose container port
EXPOSE 8000

# Run entrypoint script or start server with Gunicorn
CMD ["sh", "-c", "python manage.py migrate && gunicorn showcase.wsgi:application --bind 0.0.0.0:${PORT} --workers 3 --timeout 120 --access-logfile - --error-logfile -"]
