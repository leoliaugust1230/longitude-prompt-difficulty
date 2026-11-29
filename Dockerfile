# syntax=docker/dockerfile:1
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app
COPY requirements.lock pyproject.toml ./
# Optional corporate/proxy CA for pip, passed as a build secret so it never lands in a layer:
#   docker build --secret id=pipcert,src=/path/to/ca.crt -t pdc .
RUN --mount=type=secret,id=pipcert,required=false \
    if [ -f /run/secrets/pipcert ]; then export PIP_CERT=/run/secrets/pipcert; fi; \
    pip install -r requirements.lock
COPY . .
ENV PYTHONPATH=/app/src

# LONGITUDE_API_KEY (or ANTHROPIC_API_KEY) is passed at run time (never baked into the image).
ENTRYPOINT ["python", "-m", "pdc"]
CMD ["--help"]
