FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY main.py .
COPY profile_sync.py .

USER nobody

CMD ["python", "main.py"]
