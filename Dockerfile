FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY locks/dev.txt /tmp/dev.txt
RUN pip install --no-cache-dir --require-hashes -r /tmp/dev.txt && pip check
RUN useradd -m -u 10001 erp
COPY --chown=erp:erp . /app
USER erp
