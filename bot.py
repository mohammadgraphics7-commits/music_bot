import os
import glob
import time
import re
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import httpx
import yt_dlp
import imageio_ffmpeg


# =========================
# CONFIG
# =========================

TOKEN = os.getenv("TOKEN")

if not TOKEN:
    raise RuntimeError("TOKEN environment variable is missing")

API_URL = f"https://api.telegram.org/bot{TOKEN}"

PORT = int(os.getenv("PORT", "10000"))
RENDER_URL = os.getenv("RENDER_EXTERNAL_URL")

FFMPEG_PATH = imageio_ffmpeg.get_ffmpeg_exe()

client = httpx.Client(
    timeout=httpx.Timeout(
        connect=30,
        read=60,
        write=300,
        pool=300
    )
)


# =========================
# TELEGRAM API
# =========================

def telegram(method, data=None):
    try:
        response = client.post(
            f"{API_URL}/{method}",
            data=data or {}
        )

        response.raise_for_status()
        return response.json()

    except Exception as error:
        print("TELEGRAM ERROR:", repr(error))
        return None


def send_message(chat_id, text):
    result = telegram(
        "sendMessage",
        {
            "chat_id": chat_id,
            "text": text
        }
    )

    if result and result.get("ok"):
        return result["result"]["message_id"]

    return None


def edit_message(chat_id, message_id, text):
    telegram(
        "editMessageText",
        {
            "chat_id": chat_id,
            "message_id": message_id,
            "text": text
        }
    )


def delete_message(chat_id, message_id):
    telegram(
        "deleteMessage",
        {
            "chat_id": chat_id,
            "message_id": message_id
        }
    )


def send_audio(chat_id, filepath, title=None, performer=None):
    try:
        with open(filepath, "rb") as audio_file:

            files = {
                "audio": (
                    os.path.basename(filepath),
                    audio_file,
                    "audio/mpeg"
                )
            }

            data = {
                "chat_id": str(chat_id)
            }

            if title:
                data["title"] = title[:64]

            if performer:
                data["performer"] = performer[:64]

            response = client.post(
                f"{API_URL}/sendAudio",
                data=data,
                files=files,
                timeout=httpx.Timeout(
                    connect=30,
                    read=300,
                    write=300,
                    pool=300
                )
            )

            response.raise_for_status()

            result = response.json()

            if not result.get("ok"):
                print("SEND AUDIO ERROR:", result)

            return result

    except Exception as error:
        print("SEND AUDIO ERROR:", repr(error))
        return None


# =========================
# PROGRESS
# =========================

class DownloadProgress:

    def __init__(self, chat_id, message_id):
        self.chat_id = chat_id
        self.message_id = message_id

        self.last_update = 0
        self.last_percent = -1

    def hook(self, data):

        if data.get("status") != "downloading":
            return

        now = time.time()

        downloaded = data.get("downloaded_bytes", 0)
        total = data.get("total_bytes") or data.get("total_bytes_estimate")

        if total:
            percent = int(downloaded * 100 / total)
        else:
            percent = 0

        speed = data.get("speed")

        if speed:
            if speed > 1024 * 1024:
                speed_text = f"{speed / 1024 / 1024:.1f} MB/s"
            else:
                speed_text = f"{speed / 1024:.0f} KB/s"
        else:
            speed_text = "نامشخص"

        if (
            now - self.last_update >= 5
            or percent != self.last_percent
        ):

            self.last_update = now
            self.last_percent = percent

            bars = int(percent / 10)

            progress_bar = "█" * bars + "░" * (10 - bars)

            text = (
                f"🎵 در حال دانلود...\n\n"
                f"[{progress_bar}] {percent}%\n"
                f"سرعت: {speed_text}"
            )

            try:
                edit_message(
                    self.chat_id,
                    self.message_id,
                    text
                )
            except Exception:
                pass


# =========================
# URL DETECTION
# =========================

def detect_service(url):

    url_lower = url.lower()

    if (
        "youtube.com" in url_lower
        or "youtu.be" in url_lower
        or "youtube-nocookie.com" in url_lower
    ):
        return "youtube"

    if (
        "soundcloud.com" in url_lower
        or "on.soundcloud.com" in url_lower
    ):
        return "soundcloud"

    if (
        "spotify.com" in url_lower
        or "open.spotify.com" in url_lower
    ):
        return "spotify"

    if (
        "radiojavan.com" in url_lower
        or "play.radiojavan.com" in url_lower
    ):
        return "radiojavan"

    return None


# =========================
# DOWNLOAD
# =========================

def download_music(url, service, progress_hook):

    filename = None

    if service == "youtube":

        options = {
            "format": "bestaudio/best",

            "js_runtimes": {
                "deno": {}
            },

            "remote_components": [
                "ejs:npm"
            ],

            "outtmpl": "music_%(id)s.%(ext)s",

            "noplaylist": True,

            "quiet": True,
            "no_warnings": False,

            "socket_timeout": 60,

            "retries": 5,
            "fragment_retries": 5,

            "ffmpeg_location": FFMPEG_PATH,

            "progress_hooks": [
                progress_hook
            ],

            "postprocessors": [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "320"
                }
            ]
        }

    elif service == "soundcloud":

        options = {
            "format": "bestaudio/best",

            "outtmpl": "music_%(id)s.%(ext)s",

            "noplaylist": True,

            "quiet": True,
            "no_warnings": False,

            "socket_timeout": 60,

            "retries": 5,
            "fragment_retries": 5,

            "extractor_retries": 3,
            "file_access_retries": 5,

            "continuedl": True,
            "nopart": True,

            "ffmpeg_location": FFMPEG_PATH,

            "progress_hooks": [
                progress_hook
            ],

            "postprocessors": [
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": "mp3",
                    "preferredquality": "320"
                }
            ]
        }

    else:
        raise RuntimeError("Unsupported service")

    print("YT-DLP START:", url)

    try:

        with yt_dlp.YoutubeDL(options) as ydl:

            info = ydl.extract_info(
                url,
                download=True
            )

            if not info:
                raise RuntimeError("No media information returned")

            title = info.get("title") or "Unknown"

            artist = (
                info.get("artist")
                or info.get("uploader")
                or info.get("creator")
            )

            requested_downloads = info.get(
                "requested_downloads"
            )

            if requested_downloads:

                for item in requested_downloads:

                    path = item.get("filepath")

                    if path and os.path.exists(path):
                        filename = path
                        break

            if not filename:

                video_id = info.get("id")

                if video_id:

                    candidates = glob.glob(
                        f"music_{video_id}.*"
                    )

                    mp3_candidates = [
                        x for x in candidates
                        if x.lower().endswith(".mp3")
                    ]

                    if mp3_candidates:
                        filename = mp3_candidates[0]

                    elif candidates:
                        filename = candidates[0]

            if not filename or not os.path.exists(filename):

                candidates = glob.glob("music_*.*")

                if candidates:

                    candidates.sort(
                        key=os.path.getmtime,
                        reverse=True
                    )

                    filename = candidates[0]

            if not filename or not os.path.exists(filename):

                raise RuntimeError(
                    "Downloaded file was not found"
                )

            return filename, title, artist

    except Exception as error:

        print(
            "DOWNLOAD ERROR:",
            repr(error)
        )

        raise


# =========================
# MESSAGE HANDLER
# =========================

def handle_message(message):

    chat = message.get("chat", {})
    chat_id = chat.get("id")

    text = message.get("text", "")

    if not chat_id:
        return

    if text == "/start":

        send_message(
            chat_id,
            "🎵 سلام!\n\n"
            "لینک آهنگ را بفرست تا بررسی کنم.\n\n"
            "پشتیبانی فعلی:\n"
            "✅ SoundCloud\n"
            "⚠️ YouTube\n"
            "ℹ️ Spotify\n"
            "ℹ️ Radio Javan"
        )

        return

    if not text:
        return

    url_match = re.search(
        r"https?://\S+",
        text
    )

    if not url_match:

        send_message(
            chat_id,
            "لطفاً لینک آهنگ را بفرست 🎵"
        )

        return

    url = url_match.group(0).rstrip(
        ".,!?)]}"
    )

    service = detect_service(url)

    if not service:

        send_message(
            chat_id,
            "این لینک از سرویس‌های پشتیبانی‌شده نیست."
        )

        return

    # =========================
    # SPOTIFY
    # =========================

    if service == "spotify":

        send_message(
            chat_id,
            "ℹ️ لینک Spotify شناسایی شد.\n"
            "دانلود مستقیم Spotify فعلاً فعال نیست."
        )

        return

    # =========================
    # RADIO JAVAN
    # =========================

    if service == "radiojavan":

        send_message(
            chat_id,
            "ℹ️ لینک Radio Javan شناسایی شد.\n"
            "دانلود مستقیم Radio Javan فعلاً فعال نیست."
        )

        return

    # =========================
    # DOWNLOAD
    # =========================

    status_message = send_message(
        chat_id,
        "🔎 در حال بررسی لینک..."
    )

    progress = DownloadProgress(
        chat_id,
        status_message
    )

    try:

        print(
            "DOWNLOAD START:",
            url
        )

        filename, title, artist = download_music(
            url,
            service,
            progress.hook
        )

        print(
            "DOWNLOAD SUCCESS:",
            filename
        )

        edit_message(
            chat_id,
            status_message,
            "📤 در حال ارسال آهنگ..."
        )

        result = send_audio(
            chat_id,
            filename,
            title=title,
            performer=artist
        )

        if result and result.get("ok"):

            delete_message(
                chat_id,
                status_message
            )

        else:

            edit_message(
                chat_id,
                status_message,
                "❌ ارسال آهنگ انجام نشد."
            )

    except Exception as error:

        error_text = str(error)

        print(
            "FINAL ERROR:",
            repr(error)
        )

        # YouTube rate-limit / access error
        if service == "youtube" and (
            "429" in error_text
            or "403" in error_text
            or "Failed to extract any player response"
            in error_text
        ):

            edit_message(
                chat_id,
                status_message,
                "⚠️ YouTube در حال حاضر از سمت سرور "
                "قابل دریافت نیست.\n\n"
                "SoundCloud همچنان فعال است."
            )

        else:

            edit_message(
                chat_id,
                status_message,
                "❌ دانلود آهنگ انجام نشد."
            )

    finally:

        # Clean downloaded files
        try:

            for file in glob.glob(
                "music_*.*"
            ):

                try:
                    os.remove(file)
                except Exception:
                    pass

        except Exception:
            pass


# =========================
# WEBHOOK SERVER
# =========================

class Handler(BaseHTTPRequestHandler):

    def do_GET(self):

        if self.path == "/":

            self.send_response(200)
            self.send_header(
                "Content-Type",
                "text/plain; charset=utf-8"
            )
            self.end_headers()

            self.wfile.write(
                b"Music bot is running."
            )

        else:

            self.send_response(404)
            self.end_headers()

    def do_POST(self):

        if self.path != "/telegram":

            self.send_response(404)
            self.end_headers()

            return

        try:

            content_length = int(
                self.headers.get(
                    "Content-Length",
                    0
                )
            )

            body = self.rfile.read(
                content_length
            )

            import json

            update = json.loads(
                body.decode("utf-8")
            )

            self.send_response(200)
            self.send_header(
                "Content-Type",
                "text/plain"
            )
            self.end_headers()

            self.wfile.write(
                b"OK"
            )

            message = update.get(
                "message"
            )

            if message:

                thread = threading.Thread(
                    target=handle_message,
                    args=(message,),
                    daemon=True
                )

                thread.start()

        except Exception as error:

            print(
                "WEBHOOK ERROR:",
                repr(error)
            )

            try:

                self.send_response(200)
                self.end_headers()

            except Exception:
                pass

    def log_message(
        self,
        format,
        *args
    ):

        return


# =========================
# WEBHOOK SETUP
# =========================

def setup_webhook():

    print(
        "Checking Telegram connection..."
    )

    result = telegram(
        "getMe"
    )

    if not result or not result.get("ok"):

        raise RuntimeError(
            "Telegram connection failed"
        )

    username = result["result"].get(
        "username"
    )

    print(
        f"Connected to @{username}"
    )

    if not RENDER_URL:

        raise RuntimeError(
            "RENDER_EXTERNAL_URL is missing"
        )

    webhook_url = (
        RENDER_URL.rstrip("/")
        + "/telegram"
    )

    print(
        "Setting webhook:",
        webhook_url
    )

    result = telegram(
        "setWebhook",
        {
            "url": webhook_url
        }
    )

    if not result or not result.get("ok"):

        raise RuntimeError(
            "Failed to set Telegram webhook"
        )

    print(
        "Webhook set successfully."
    )


# =========================
# MAIN
# =========================

def main():

    setup_webhook()

    server = HTTPServer(
        ("0.0.0.0", PORT),
        Handler
    )

    print(
        f"Bot is running on port {PORT}..."
    )

    server.serve_forever()


if __name__ == "__main__":
    main()
