# ====================================================================
# Run the framework exactly like CI does, on any machine with Docker
# ====================================================================
# Build:  docker build -t automation-framework .
# Run:    docker run --rm --env-file .env automation-framework
# Suite:  docker run --rm --env-file .env automation-framework -m regression --env=uat
#
# The base image already contains Chromium + system libraries matching
# Playwright 1.58.0. Keep this tag in sync with requirements.txt.
# ====================================================================

FROM mcr.microsoft.com/playwright/python:v1.58.0-noble

WORKDIR /framework

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    BROWSER_CHANNEL=chromium

# Copy requirements first so Docker can cache the install layer
COPY requirements.txt .
RUN pip install --no-cache-dir --break-system-packages -r requirements.txt

COPY . .

ENTRYPOINT ["pytest"]
CMD ["-m", "smoke", "--env=dev"]
