FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 UV_INSTALL_DIR=/usr/local/bin
WORKDIR /app

# 1) Chromium + Fonts
RUN apt-get update && apt-get install -y --no-install-recommends \
      chromium ca-certificates \
      fonts-noto fonts-liberation \
    && rm -rf /var/lib/apt/lists/*

# 2) install uv
RUN apt-get update && apt-get install -y --no-install-recommends \
      curl ca-certificates tar xz-utils \
    && curl -LsSf https://astral.sh/uv/install.sh | sh \
    && rm -rf /var/lib/apt/lists/*

# 3) cache deps
COPY pyproject.toml uv.lock* ./
RUN uv sync --no-dev

# 4) add the app
COPY src ./src

EXPOSE 8000

CMD ["uv", "run", "web-snippets"]
