FROM python:3.11.14-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HOME=/tmp
WORKDIR /app
COPY hardware/air.py hardware/backend.py hardware/bridge.py hardware/bark_net.py hardware/bark_vault.py hardware/instance.py hardware/qrencoder.py hardware/watchpush.py hardware/win_access.py ./
COPY hardware/mqt/__init__.py ./mqt/
USER 10001:10001
ENTRYPOINT ["python", "backend.py"]
