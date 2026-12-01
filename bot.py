import os
import io
import re
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import List, Optional

import pytz
from dotenv import load_dotenv
from PIL import Image
import imageio.v3 as iio

from telegram import Update, InputFile
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    JobQueue,
)

load_dotenv()

# ---------- CONFIG ----------
TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CAMERA_URL = "https://kamera.atlas.vegvesen.no/api/images/3000699_1"
DATA_DIR = Path(os.getenv("DATA_DIR", "/data/images"))
TIMEZONE = pytz.timezone(os.getenv("TIMEZONE", "Europe/Oslo"))
MAX_AGE_DAYS = int(os.getenv("MAX_AGE_DAYS", "30"))          # keep last month
CAPTURE_INTERVAL_MIN = 10
ALLOWED_USER_IDS = {
    int(x) for x in os.getenv("ALLOWED_USER_IDS", "").split(",") if x.strip()
}

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

DATA_DIR.mkdir(parents=True, exist_ok=True)


def now_local() -> datetime:
    return datetime.now(TIMEZONE)


def ts_filename(dt: datetime) -> str:
    return dt.strftime("%Y%m%d_%H%M") + ".jpg"


def parse_user_time(text: str) -> Optional[datetime]:
    """Parse absolute datetime strings."""
    text = text.strip()
    formats = [
        "%Y-%m-%d %H:%M",
        "%Y-%m-%d %H:%M:%S",
        "%d.%m.%Y %H:%M",
        "%d/%m/%Y %H:%M",
        "%Y%m%d_%H%M",
        "%Y-%m-%dT%H:%M",
        "%Y-%m-%d",
    ]
    for fmt in formats:
        try:
            naive = datetime.strptime(text, fmt)
            return TIMEZONE.localize(naive)
        except ValueError:
            continue
    return None


def parse_relative(text: str) -> Optional[timedelta]:
    """Parse relative expressions like 'last 6h', 'last 1d', 'last week'."""
    text = text.lower().strip()
    text = text.replace("last ", "").replace("past ", "")

    # Common shortcuts
    if text in ("week", "1w", "7d", "7 days"):
        return timedelta(days=7)
    if text in ("day", "1d", "24h", "1 day"):
        return timedelta(days=1)
    if text in ("hour", "1h"):
        return timedelta(hours=1)

    # Pattern: number + unit
    match = re.match(r"^(\d+)\s*(h|hours?|d|days?|w|weeks?|m|min|minutes?)$", text)
    if not match:
        return None

    value = int(match.group(1))
    unit = match.group(2)

    if unit.startswith("h"):
        return timedelta(hours=value)
    if unit.startswith("d"):
        return timedelta(days=value)
    if unit.startswith("w"):
        return timedelta(weeks=value)
    if unit.startswith("m"):
        return timedelta(minutes=value)

    return None


def parse_time_arg(text: str) -> Optional[datetime]:
    """Try relative first, then absolute."""
    delta = parse_relative(text)
    if delta is not None:
        return now_local() - delta
    return parse_user_time(text)


def list_images_in_range(start: datetime, end: datetime, step_min: int = 10) -> List[Path]:
    """Return sorted list of image paths inside [start, end] with given step."""
    if step_min % 10 != 0 or step_min < 10:
        step_min = 10

    files = []
    current = start
    while current <= end:
        rounded = current.replace(
            minute=(current.minute // 10) * 10, second=0, microsecond=0
        )
        fname = DATA_DIR / ts_filename(rounded)
        if fname.exists():
            files.append(fname)
        current += timedelta(minutes=step_min)
    return files


def prune_old_images():
    cutoff = now_local() - timedelta(days=MAX_AGE_DAYS)
    removed = 0
    for f in DATA_DIR.glob("*.jpg"):
        try:
            dt = datetime.strptime(f.stem, "%Y%m%d_%H%M")
            dt = TIMEZONE.localize(dt)
            if dt < cutoff:
                f.unlink()
                removed += 1
        except Exception:
            continue
    if removed:
        logger.info(f"Pruned {removed} old images")


async def capture_image(context: ContextTypes.DEFAULT_TYPE = None):
    """Download current frame and save with timestamp."""
    try:
        import urllib.request

        with urllib.request.urlopen(CAMERA_URL, timeout=30) as resp:
            data = resp.read()
        dt = now_local().replace(second=0, microsecond=0)
        dt = dt.replace(minute=(dt.minute // 10) * 10)
        path = DATA_DIR / ts_filename(dt)
        path.write_bytes(data)
        logger.info(f"Saved {path.name} ({len(data)} bytes)")
        prune_old_images()
    except Exception as e:
        logger.error(f"Capture failed: {e}")


def is_allowed(user_id: int) -> bool:
    if not ALLOWED_USER_IDS:
        return True
    return user_id in ALLOWED_USER_IDS


# ---------- BOT HANDLERS ----------
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_allowed(update.effective_user.id):
        await update.message.reply_text("Not authorized.")
        return
    await update.message.reply_text(
        "Kaperskaret camera bot 📷\n\n"
        "Commands:\n"
        "/status – storage & latest image\n"
        "/capture – force a capture now\n"
        "/gif <start> [end] [step]\n"
        "/video <start> [end] [step]\n\n"
        "Start can be relative or absolute:\n"
        "• last 6h\n"
        "• last 1d / last day\n"
        "• last week / last 7d\n"
        "• 2026-12-01 08:00\n\n"
        "End is optional (defaults to now)\n"
        "step = minutes between frames (multiple of 10, default 10)\n\n"
        "Examples:\n"
        "/gif last 6h\n"
        "/gif last 1d 20\n"
        "/gif last week\n"
        "/video last 12h\n"
        "/gif 2026-12-01 08:00 2026-12-01 14:00"
    )


async def status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_allowed(update.effective_user.id):
        return
    files = sorted(DATA_DIR.glob("*.jpg"))
    if not files:
        await update.message.reply_text("No images stored yet.")
        return
    total_size = sum(f.stat().st_size for f in files) / 1024 / 1024
    oldest = files[0].stem
    newest = files[-1].stem
    await update.message.reply_text(
        f"Images: {len(files)}\n"
        f"Size: {total_size:.1f} MB\n"
        f"Oldest: {oldest}\n"
        f"Newest: {newest}\n"
        f"Keeping last: {MAX_AGE_DAYS} days"
    )


async def capture_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not is_allowed(update.effective_user.id):
        return
    await update.message.reply_text("Capturing…")
    await capture_image()
    await update.message.reply_text("Done.")


async def make_media(update: Update, context: ContextTypes.DEFAULT_TYPE, as_gif: bool = True):
    if not is_allowed(update.effective_user.id):
        return

    args = context.args
    if len(args) < 1:
        await update.message.reply_text(
            "Usage:\n"
            f"/{'gif' if as_gif else 'video'} <start> [end] [step_minutes]\n\n"
            "Start can be absolute or relative:\n"
            "• last 6h\n"
            "• last 1d / last day\n"
            "• last week / last 7d\n"
            "• 2026-12-01 08:00\n\n"
            "End is optional (defaults to now).\n"
            "step_minutes must be multiple of 10 (default 10).\n\n"
            "Examples:\n"
            f"/{'gif' if as_gif else 'video'} last 6h\n"
            f"/{'gif' if as_gif else 'video'} last 1d 20\n"
            f"/{'gif' if as_gif else 'video'} last week\n"
            f"/{'gif' if as_gif else 'video'} 2026-12-01 08:00\n"
            f"/{'gif' if as_gif else 'video'} 2026-12-01 08:00 2026-12-01 14:00 20"
        )
        return

    start = None
    end = None
    step = 10

    try:
        # First argument is always the start (relative or absolute)
        start_arg = args[0]
        remaining = args[1:]

        # Handle "last 6h" written as two tokens
        if start_arg.lower() in ("last", "past") and remaining:
            start_arg = f"{start_arg} {remaining[0]}"
            remaining = remaining[1:]

        start = parse_time_arg(start_arg)
        if not start:
            await update.message.reply_text(
                f"Could not understand start time: `{start_arg}`\n"
                "Try: last 6h, last 1d, last week, or 2026-12-01 08:00"
            )
            return

        # Optional end time
        if remaining:
            end_candidate = remaining[0]
            looks_like_time = (
                re.match(r"^\d", end_candidate)
                or ":" in end_candidate
                or end_candidate.lower() in ("last", "past")
            )
            if looks_like_time:
                if end_candidate.lower() in ("last", "past") and len(remaining) > 1:
                    end_arg = f"{end_candidate} {remaining[1]}"
                    remaining = remaining[2:]
                else:
                    end_arg = end_candidate
                    remaining = remaining[1:]

                end = parse_time_arg(end_arg)
                if end is None:
                    # Maybe user meant step instead of end
                    try:
                        step = int(end_candidate)
                        remaining = []
                    except ValueError:
                        await update.message.reply_text(f"Could not parse end time: {end_arg}")
                        return

        # Remaining should be step
        if remaining:
            try:
                step = int(remaining[0])
            except ValueError:
                await update.message.reply_text("Step must be a number (multiple of 10).")
                return

    except Exception:
        logger.exception("Argument parsing error")
        await update.message.reply_text("Could not parse arguments. Check the format.")
        return

    if end is None:
        end = now_local()

    if start >= end:
        await update.message.reply_text("Start time must be before end time.")
        return

    if step % 10 != 0 or step < 10:
        step = 10

    files = list_images_in_range(start, end, step)
    if len(files) < 2:
        await update.message.reply_text(
            f"Only {len(files)} image(s) found in that range.\n"
            f"Range: {start.strftime('%Y-%m-%d %H:%M')} → {end.strftime('%Y-%m-%d %H:%M')}"
        )
        return

    await update.message.reply_text(
        f"Building {'GIF' if as_gif else 'video'} from {len(files)} frames\n"
        f"({start.strftime('%Y-%m-%d %H:%M')} → {end.strftime('%Y-%m-%d %H:%M')})"
    )

    try:
        images = [Image.open(f).convert("RGB") for f in files]

        buf = io.BytesIO()
        if as_gif:
            duration = max(80, min(400, 2000 // max(1, len(images))))
            images[0].save(
                buf,
                format="GIF",
                save_all=True,
                append_images=images[1:],
                duration=duration,
                loop=0,
                optimize=True,
            )
            buf.seek(0)
            await update.message.reply_animation(
                animation=InputFile(buf, filename="kamera.gif"),
                caption=(
                    f"{len(files)} frames\n"
                    f"{start.strftime('%Y-%m-%d %H:%M')} → {end.strftime('%Y-%m-%d %H:%M')}"
                ),
            )
        else:
            frames = [iio.imread(f) for f in files]
            fps = max(1, min(8, len(frames) // 6))
            iio.imwrite(buf, frames, extension=".mp4", fps=fps)
            buf.seek(0)
            await update.message.reply_video(
                video=InputFile(buf, filename="kamera.mp4"),
                caption=(
                    f"{len(files)} frames\n"
                    f"{start.strftime('%Y-%m-%d %H:%M')} → {end.strftime('%Y-%m-%d %H:%M')}"
                ),
            )
    except Exception as e:
        logger.exception("Media creation failed")
        await update.message.reply_text(f"Failed to create media: {e}")


async def gif_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await make_media(update, context, as_gif=True)


async def video_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await make_media(update, context, as_gif=False)


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await start(update, context)


def main():
    if not TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN environment variable is not set")

    app = Application.builder().token(TOKEN).build()

    # Periodic capture every 10 minutes
    job_queue: JobQueue = app.job_queue
    job_queue.run_repeating(capture_image, interval=CAPTURE_INTERVAL_MIN * 60, first=10)

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("status", status))
    app.add_handler(CommandHandler("capture", capture_cmd))
    app.add_handler(CommandHandler("gif", gif_cmd))
    app.add_handler(CommandHandler("video", video_cmd))

    logger.info("Bot starting…")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
