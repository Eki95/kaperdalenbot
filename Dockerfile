FROM python:3.12-slim

# Install ffmpeg (needed for MP4 videos)
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY bot.py .

# Persistent volume will be mounted at /data
ENV DATA_DIR=/data/images
ENV PYTHONUNBUFFERED=1

CMD ["python", "bot.py"]
