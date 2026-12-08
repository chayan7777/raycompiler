# Backend-only FastAPI + multi-language compilers runtime (frontend hosted on GitHub Pages)
FROM python:3.13-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    EXECUTION_MODE=hybrid

WORKDIR /app

# Install C, C++, Java, Go, Ruby, PHP, and Node.js 22 (JS/TS execution)
RUN apt-get update && apt-get install -y --no-install-recommends \
      bash \
      ca-certificates \
      curl \
      default-jdk-headless \
      g++ \
      gcc \
      gnupg \
      golang-go \
      php-cli \
      ruby-full \
    && curl -fsSL https://deb.nodesource.com/setup_22.x | bash - \
    && apt-get install -y --no-install-recommends nodejs \
    && rm -rf /var/lib/apt/lists/*

COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt

COPY backend/ ./backend/

EXPOSE 8000

CMD ["sh", "-c", "uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port ${PORT:-8000} --timeout-keep-alive 75"]
