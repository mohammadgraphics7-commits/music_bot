
import os
import glob
import time
import re
import threading
import json
from http.server import BaseHTTPRequestHandler, HTTPServer

import httpx
import yt_dlp
import imageio_ffmpeg


# ==================================================
# Settings
# ==================================================

TOKEN = os.getenv("TOKEN")

if not TOKEN:
    raise RuntimeError("TOKEN environment variable is not set.")

API_URL = f"https://api.telegram.org/bot{TOKEN}"

PORT = int(os.getenv("PORT", "10000"))
RENDER_URL = os.getenv("RENDER_EXTERNAL_URL")


# ==================================================
# FFmpeg
# ==================================================

FFMPEG_PATH = imageio_ffmpeg.get_ffmpeg_exe()

print("FFMPEG:", FFMPEG_PATH)


# ==================================================
# HTTP Client
# ==================================================

client = httpx.Client(
    timeout=httpx.Timeout(
        connect=30,
        read=60,
        write=300,
        pool=300
    ),
    follow_redirects=True
)


# ==================================================
# Telegram API
# ==================================================

def telegram(method, data=None, files=None, timeout=None):

    url = f"{API_URL}/{method}"

    response = client.post(
        url,
        data=data,
        files=files,
        timeout=timeout
    )

    response.raise_for_status()

    result = response.json()

    if not result.get("ok"):
        raise Exception(result)

    return result


# ==================================================
# Send Message
# ==================================================

def send_message(chat_id, text):

    return telegram(
        "sendMessage",
        data={
            "chat_id": str(chat_id),
            "text": text
        }
    )


# ==================================================
# Edit Message
# ==================================================

def edit_message(chat_id, message_id, text):

    try:

        return telegram(
            "editMessageText",
            data={
                "chat_id": str(chat_id),
                "message_id": str(message_id),
                "text": text
            }
        )

    except Exception as error:

        print(
            "EDIT MESSAGE ERROR:",
            repr(error)
        )

        return None


# ==================================================
# Delete Message
# ==================================================

def delete_message(chat_id, message_id):

    try:

        telegram(
            "deleteMessage",
            data={
                "chat_id": str(chat_id),
                "message_id": str(message_id)
            }
        )

    except Exception as error:

        print(
            "DELETE MESSAGE ERROR:",
            repr(error)
        )


# ==================================================
# Send Audio
# ==================================================

def send_audio(
    chat_id,
    file_path,
    title,
    performer
):

    with open(file_path, "rb") as audio:

        files = {
            "audio": (
                os.path.basename(file_path),
                audio,
                "audio/mpeg"
            )
        }

        data = {
            "chat_id": str(chat_id),
            "title": title[:64],
            "performer": performer[:64],
            "caption": "🎵 MP3 | 320kbps"
        }

        return telegram(
            "sendAudio",
            data=data,
            files=files,
            timeout=300
        )


# ==================================================
# Download Progress
# ==================================================

class DownloadProgress:

    def __init__(
        self,
        chat_id,
        status_message_id,
        service_name
    ):

        self.chat_id = chat_id
        self.status_message_id = status_message_id
        self.service_name = service_name

        self.last_percent = -1
        self.last_update = 0


    def hook(self, data):

        try:

            status = data.get("status")

            if status != "downloading":
                return

            total_bytes = (
                data.get("total_bytes")
                or data.get("total_bytes_estimate")
            )

            downloaded_bytes = (
                data.get("downloaded_bytes", 0)
            )

            if not total_bytes:
                return

            percent = int(
                downloaded_bytes
                * 100
                / total_bytes
            )

            percent = max(
                0,
                min(100, percent)
            )

            now = time.time()

            # Avoid excessive Telegram API calls.
            if (
                percent == self.last_percent
                or now - self.last_update < 5
            ):
                return

            self.last_percent = percent
            self.last_update = now

            bar_length = 10

            filled = int(
                bar_length
                * percent
                / 100
            )

            bar = (
                "█" * filled
                + "░" * (bar_length - filled)
            )

            speed = data.get("speed")

            if speed:

                speed_mb = (
                    speed / 1024 / 1024
                )

                speed_text = (
                    f"\n⚡ سرعت: "
                    f"{speed_mb:.2f} MB/s"
                )

            else:

                speed_text = ""


            text = (
                f"{self.service_name}\n\n"
                "⬇️ در حال دانلود...\n\n"
                f"{bar} {percent}%"
                f"{speed_text}"
            )

            edit_message(
                self.chat_id,
                self.status_message_id,
                text
            )

        except Exception as error:

            print(
                "PROGRESS ERROR:",
                repr(error)
            )


# ==================================================
# Download Music
# ==================================================

def download_music(
    url,
    service,
    progress_hook
):

    output_template = "music_%(id)s.%(ext)s"


    # ------------------------------------------------
    # YouTube
    # ------------------------------------------------

    if service == "youtube":

        options = {

            "format": "bestaudio/best",

            "js_runtimes": ["deno"],

            "outtmpl": output_template,

            "noplaylist": True,

            "quiet": True,

            "no_warnings": True,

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
                    "preferredquality": "320",
                }
            ],
        }

        options = {

            "format": "bestaudio/best",

            "outtmpl": output_template,

            "noplaylist": True,

            "quiet": True,

            "no_warnings": True,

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
                    "preferredquality": "320",
                }
            ],
        }


    # ------------------------------------------------
    # SoundCloud
    # ------------------------------------------------

    elif service == "soundcloud":

        print(
            "SOUNDCLOUD: optimized download mode"
        )

        options = {

            "format": "bestaudio/best",

            "outtmpl": output_template,

            "noplaylist": True,

            "quiet": True,

            "no_warnings": True,

            "socket_timeout": 60,

            "retries": 5,

            "fragment_retries": 5,

            "file_access_retries": 5,

            "extractor_retries": 3,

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
                    "preferredquality": "320",
                }
            ],
        }

    else:

        raise ValueError(
            "Unsupported service"
        )


    # ------------------------------------------------
    # Start yt-dlp
    # ------------------------------------------------

    start_time = time.time()

    print(
        "YT-DLP START:",
        url
    )

    with yt_dlp.YoutubeDL(options) as ydl:

        info = ydl.extract_info(
            url,
            download=True
        )

        title = (
            info.get("title")
            or "music"
        )

        performer = (
            info.get("artist")
            or info.get("uploader")
            or "Unknown"
        )

        downloaded_file = (
            ydl.prepare_filename(info)
        )

        mp3_file = (
            os.path.splitext(downloaded_file)[0]
            + ".mp3"
        )

    elapsed = time.time() - start_time

    print(
        f"YT-DLP FINISHED IN: "
        f"{elapsed:.1f} seconds"
    )


    # ------------------------------------------------
    # Find MP3
    # ------------------------------------------------

    if not os.path.exists(mp3_file):

        mp3_files = glob.glob(
            "music_*.mp3"
        )

        if not mp3_files:

            raise FileNotFoundError(
                "MP3 file was not created."
            )

        mp3_file = max(
            mp3_files,
            key=os.path.getmtime
        )

    return (
        mp3_file,
        title,
        performer
    )


# ==================================================
# Handle Message
# ==================================================

def handle_message(
    chat_id,
    message_id,
    text
):

    if not text:
        return

    url = text.strip()


    # ==================================================
    # YouTube
    # ==================================================

    if (
        "youtube.com/" in url
        or "youtu.be/" in url
    ):

        service_name = "▶️ YouTube"
        service = "youtube"


    # ==================================================
    # SoundCloud
    # ==================================================

    elif (
        "soundcloud.com/" in url
        or "on.soundcloud.com/" in url
    ):

        service_name = "☁️ SoundCloud"
        service = "soundcloud"


    # ==================================================
    # Spotify
    # ==================================================

    elif "spotify.com/" in url:

        try:

            print(
                "SPOTIFY CHECK:",
                url
            )

            spotify_response = client.get(
                "https://open.spotify.com/oembed",
                params={
                    "url": url
                },
                timeout=30
            )

            spotify_response.raise_for_status()

            spotify_data = (
                spotify_response.json()
            )

            title = spotify_data.get(
                "title",
                "Unknown"
            )

            send_message(
                chat_id,

                "🟢 Spotify\n\n"
                f"🎵 {title}\n\n"
                "ℹ️ لینک Spotify با موفقیت "
                "شناسایی شد.\n"
                "⬇️ دانلود مستقیم از Spotify "
                "فعلاً انجام نمی‌شود."
            )

            print(
                "SPOTIFY SUCCESS:",
                title
            )

        except Exception as error:

            print(
                "SPOTIFY ERROR:",
                repr(error)
            )

            send_message(
                chat_id,

                "❌ نتونستم اطلاعات این "
                "لینک Spotify رو دریافت کنم."
            )

        return


    # ==================================================
    # Radio Javan
    # ==================================================

    elif (
        "radiojavan.com/" in url
        or "rj.app/" in url
    ):

        try:

            print(
                "RADIO JAVAN CHECK:",
                url
            )

            page = client.get(
                url,
                timeout=30
            )

            page.raise_for_status()

            html = page.text

            title = None

            match = re.search(
                r"<title[^>]*>(.*?)</title>",
                html,
                re.IGNORECASE | re.DOTALL
            )

            if match:

                title = (
                    match.group(1)
                    .strip()
                )

            if not title:

                title = "Radio Javan"

            send_message(
                chat_id,

                "🎶 Radio Javan\n\n"
                f"🎵 {title}\n\n"
                "ℹ️ لینک Radio Javan "
                "شناسایی شد.\n"
                "⬇️ دانلود مستقیم فعلاً "
                "فعال نیست."
            )

            print(
                "RADIO JAVAN SUCCESS:",
                title
            )

        except Exception as error:

            print(
                "RADIO JAVAN ERROR:",
                repr(error)
            )

            send_message(
                chat_id,

                "❌ نتونستم اطلاعات این "
                "لینک Radio Javan رو دریافت کنم."
            )

        return


    # ==================================================
    # Invalid Link
    # ==================================================

    else:

        send_message(
            chat_id,

            "❌ لطفاً یک لینک معتبر "
            "YouTube، SoundCloud، "
            "Spotify یا Radio Javan بفرست."
        )

        return


    # ==================================================
    # Download Status
    # ==================================================

    status = send_message(
        chat_id,

        f"{service_name}\n\n"
        "🔎 در حال بررسی لینک..."
    )

    status_message_id = (
        status["result"]["message_id"]
    )

    mp3_file = None


    # ==================================================
    # Download
    # ==================================================

    try:

        print(
            "DOWNLOAD START:",
            url
        )

        progress = DownloadProgress(
            chat_id,
            status_message_id,
            service_name
        )

        (
            mp3_file,
            title,
            performer
        ) = download_music(
            url,
            service,
            progress.hook
        )

        print(
            "DOWNLOAD SUCCESS:",
            title
        )

    except Exception as error:

        print(
            "DOWNLOAD ERROR:",
            repr(error)
        )

        edit_message(
            chat_id,
            status_message_id,

            f"{service_name}\n\n"
            "❌ دانلود آهنگ انجام نشد.\n\n"
            "لطفاً لینک دیگری امتحان کن."
        )

        return


    # ==================================================
    # Upload
    # ==================================================

    try:

        edit_message(
            chat_id,
            status_message_id,

            f"{service_name}\n\n"
            "📤 در حال ارسال MP3..."
        )

        print(
            "UPLOAD START:",
            title
        )

        upload_start = time.time()

        send_audio(
            chat_id,
            mp3_file,
            title,
            performer
        )

        upload_elapsed = (
            time.time() - upload_start
        )

        print(
            f"UPLOAD FINISHED IN: "
            f"{upload_elapsed:.1f} seconds"
        )

        print(
            "UPLOAD SUCCESS:",
            title
        )


        # ------------------------------------------------
        # Delete MP3
        # ------------------------------------------------

        if os.path.exists(mp3_file):

            os.remove(mp3_file)

            print(
                "FILE DELETED:",
                mp3_file
            )


        # ------------------------------------------------
        # Delete status
        # ------------------------------------------------

        delete_message(
            chat_id,
            status_message_id
        )


    except Exception as error:

        print(
            "UPLOAD ERROR:",
            repr(error)
        )

        edit_message(
            chat_id,
            status_message_id,

            f"{service_name}\n\n"
            "⚠️ آهنگ دانلود شد اما "
            "در ارسال به تلگرام "
            "مشکلی پیش آمد."
        )


        if (
            mp3_file
            and os.path.exists(mp3_file)
        ):

            try:

                os.remove(mp3_file)

                print(
                    "FILE DELETED AFTER ERROR:",
                    mp3_file
                )

            except Exception as delete_error:

                print(
                    "DELETE ERROR:",
                    repr(delete_error)
                )


# ==================================================
# Process Telegram Update
# ==================================================

def process_update(update):

    try:

        message = update.get("message")

        if not message:
            return

        chat = message.get("chat")

        if not chat:
            return

        chat_id = chat["id"]

        text = message.get("text")

        if not text:
            return

        text = text.strip()

        print(
            "MESSAGE:",
            text
        )


        # ------------------------------------------------
        # /start
        # ------------------------------------------------

        if text.startswith("/start"):

            send_message(

                chat_id,

                "سلام 👋\n\n"

                "🎵 لینک آهنگ رو بفرست.\n\n"

                "پشتیبانی:\n"

                "▶️ YouTube\n"
                "☁️ SoundCloud\n"
                "🟢 Spotify\n"
                "🎶 Radio Javan\n\n"

                "🎧 خروجی: MP3\n"
                "🔥 کیفیت: 320kbps"

            )

            return


        handle_message(

            chat_id,

            message["message_id"],

            text

        )

    except Exception as error:

        print(
            "UPDATE ERROR:",
            repr(error)
        )


# ==================================================
# HTTP Server
# ==================================================

class Handler(BaseHTTPRequestHandler):

    def log_message(self, format, *args):
        return


    def do_GET(self):

        if self.path == "/":

            self.send_response(200)

            self.send_header(
                "Content-Type",
                "text/plain; charset=utf-8"
            )

            self.end_headers()

            self.wfile.write(
                b"Music Downloader Bot is running."
            )

            return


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

            update = json.loads(
                body.decode("utf-8")
            )


            # Telegram must receive 200 quickly.
            self.send_response(200)
            self.send_header(
                "Content-Type",
                "text/plain"
            )
            self.end_headers()
            self.wfile.write(b"OK")


            # Process in background.
            thread = threading.Thread(
                target=process_update,
                args=(update,),
                daemon=True
            )

            thread.start()


        except Exception as error:

            print(
                "WEBHOOK ERROR:",
                repr(error)
            )

            try:

                self.send_response(500)
                self.end_headers()

            except Exception:
                pass


# ==================================================
# Telegram Webhook
# ==================================================

def setup_webhook():

    print(
        "Checking Telegram connection..."
    )

    result = telegram(
        "getMe"
    )

    bot_name = (
        result["result"].get(
            "username",
            "Unknown"
        )
    )

    print(
        f"Connected to @{bot_name}"
    )


    if not RENDER_URL:

        raise RuntimeError(
            "RENDER_EXTERNAL_URL is not set."
        )


    webhook_url = (
        RENDER_URL.rstrip("/")
        + "/telegram"
    )

    print(
        "WEBHOOK URL:",
        webhook_url
    )


    result = telegram(
        "setWebhook",
        data={
            "url": webhook_url
        }
    )

    print(
        "WEBHOOK SET:",
        result
    )


# ==================================================
# Main
# ==================================================

def main():

    setup_webhook()

    server = HTTPServer(
        ("0.0.0.0", PORT),
        Handler
    )

    print(
        f"Web server running on port {PORT}"
    )

    print(
        "Bot is running..."
    )

    try:

        server.serve_forever()

    except KeyboardInterrupt:

        print(
            "\nBot stopped."
        )

    finally:

        server.server_close()
        client.close()


# ==================================================
# Start
# ==================================================

if __name__ == "__main__":

    main()
