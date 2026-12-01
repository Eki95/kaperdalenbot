# Kaperskaret Camera Telegram Bot

Telegram bot that automatically captures images every 10 minutes from the public Statens vegvesen webcam (Kaperskaret) and lets you create GIFs or short videos from any time range.

## Features

- Captures the camera image every 10 minutes
- Stores the last **30 days** of images (configurable)
- Create animated GIFs or MP4 videos via Telegram
- Supports relative times: `last 6h`, `last 1d`, `last week`, etc.
- End time is optional (defaults to now)
- Frame interval adjustable in 10-minute steps
- Private mode (whitelist Telegram user IDs)
- Designed for Railway with persistent volume

## Commands

| Command | Description |
|---------|-------------|
| `/start` / `/help` | Show help |
| `/status` | Show how many images are stored and storage usage |
| `/capture` | Force an immediate capture |
| `/gif <start> [end] [step]` | Create a GIF |
| `/video <start> [end] [step]` | Create an MP4 video |

### Time formats

**Relative (recommended):**
- `last 6h`
- `last 12h`
- `last 1d` / `last day`
- `last 2d`
- `last week` / `last 7d`

**Absolute:**
- `2026-12-01 08:00`
- `01.12.2026 14:30`

**Examples:**
```
/gif last 6h
/gif last 1d 20
/gif last week
/video last 12h
/gif 2026-12-01 08:00
/gif 2026-12-01 08:00 2026-12-01 14:00 20
```

## Deploy on Railway

### 1. Create the bot
1. Open Telegram and talk to [@BotFather](https://t.me/BotFather)
2. Send `/newbot` and follow the instructions
3. Copy the bot token

### 2. Push to GitHub
1. Create a new repository on GitHub
2. Upload all files from this folder (or clone and push)

### 3. Deploy on Railway
1. Go to [railway.app](https://railway.app) and create a new project
2. Click **New** → **GitHub Repo** and select your repository
3. Railway should detect the `Dockerfile` automatically

### 4. Add a Volume (important!)
1. In your service, go to **Variables** or **Settings**
2. Create a **Volume**
3. Mount path: `/data`
4. Size: 0.5 GB is enough for ~30 days (or more if you want)

### 5. Set environment variables
In the Railway service → **Variables**:

| Variable | Required | Example | Description |
|----------|----------|---------|-------------|
| `TELEGRAM_BOT_TOKEN` | Yes | `123456:ABC...` | Token from BotFather |
| `DATA_DIR` | No | `/data/images` | Where images are stored |
| `TIMEZONE` | No | `Europe/Oslo` | Timezone for timestamps |
| `MAX_AGE_DAYS` | No | `30` | How many days of images to keep |
| `ALLOWED_USER_IDS` | No | `123456789` | Comma-separated Telegram user IDs. Leave empty = public |

### 6. Deploy
Click **Deploy**. The bot will start capturing automatically every 10 minutes.

## Local testing

```bash
cp .env.example .env
# Edit .env and put your TELEGRAM_BOT_TOKEN

python -m venv venv
source venv/bin/activate   # Windows: venv\Scripts\activate
pip install -r requirements.txt

# Create local data folder
mkdir -p data/images
export DATA_DIR=./data/images

python bot.py
```

## Storage estimate

- Image size ≈ 55–60 KB
- 6 images per hour → ≈ 8 MB per day
- 30 days → ≈ 240 MB

Fits comfortably in Railway’s free 0.5 GB volume.

## Notes about Railway free tier

Railway Free gives ≈ $1 of usage credit per month.  
A long-polling Telegram bot stays awake (because of outbound traffic) and will eventually use up the free credit.

For reliable 24/7 operation you will most likely need the **Hobby** plan ($5/month).

## License

Public domain / MIT – do whatever you want with it.
