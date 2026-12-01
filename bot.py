import os
import glob
import time
import re
import httpx
import yt_dlp


# ==================================================
# Telegram Bot Token
# ==================================================

TOKEN = "9270007738:AAG4IBD90muXxoBLorbCBaywazf__uYwNVk"

API_URL = f"https://api.telegram.org/bot{TOKEN}"


# ==================================================
# HTTP Client
# ==================================================

client = httpx.Client(
    timeout=httpx.Timeout(
        connect=30,
        read=60,
        write=180,
        pool=180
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
            "chat_id": chat_id,
            "text": text
        }
    )


# ==================================================
# Delete Message
# ==================================================

def delete_message(chat_id, message_id):

    try:

        telegram(
            "deleteMessage",
            data={
                "chat_id": chat_id,
                "message_id": message_id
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
# Download Music
# ==================================================

def download_music(url, service):

    output_template = "music_%(id)s.%(ext)s"

    # ------------------------------------------------
    # YouTube
    # ------------------------------------------------

    if service == "youtube":

        options = {

            "format": "bestaudio/best",

            "outtmpl": output_template,

            "noplaylist": True,

            "quiet": True,

            "no_warnings": True,

            "socket_timeout": 60,

            "retries": 5,

            "fragment_retries": 5,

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

            # مهم برای SoundCloud
            "socket_timeout": 30,

            # جلوگیری از retryهای طولانی
            "retries": 2,

            "fragment_retries": 2,

            "file_access_retries": 2,

            "extractor_retries": 2,

            # عدم تلاش بی‌نهایت
            "continuedl": False,

            "nopart": True,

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
        f"YT-DLP FINISHED IN: {elapsed:.1f} seconds"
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
        "⏳ در حال دانلود آهنگ..."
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

        (
            mp3_file,
            title,
            performer
        ) = download_music(
            url,
            service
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

        try:

            telegram(
                "editMessageText",

                data={
                    "chat_id": str(chat_id),

                    "message_id": str(
                        status_message_id
                    ),

                    "text":
                        f"{service_name}\n\n"
                        "❌ دانلود آهنگ انجام نشد."
                }
            )

        except Exception as edit_error:

            print(
                "STATUS ERROR:",
                repr(edit_error)
            )

        return


    # ==================================================
    # Upload
    # ==================================================

    try:

        telegram(
            "editMessageText",

            data={
                "chat_id": str(chat_id),

                "message_id": str(
                    status_message_id
                ),

                "text":
                    f"{service_name}\n\n"
                    "📤 در حال ارسال MP3..."
            }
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

        try:

            telegram(
                "editMessageText",

                data={
                    "chat_id": str(chat_id),

                    "message_id": str(
                        status_message_id
                    ),

                    "text":
                        f"{service_name}\n\n"
                        "⚠️ آهنگ دانلود شد اما "
                        "در ارسال به تلگرام "
                        "مشکلی پیش آمد."
                }
            )

        except Exception as edit_error:

            print(
                "STATUS ERROR:",
                repr(edit_error)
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
# Main Polling
# ==================================================

def main():

    print(
        "Checking Telegram connection..."
    )

    try:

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

    except Exception as error:

        print(
            "TELEGRAM CONNECTION ERROR:",
            repr(error)
        )

        return


    print(
        "Bot is running..."
    )

    offset = None


    # ==================================================
    # Polling
    # ==================================================

    while True:

        try:

            data = {

                "timeout": 5,

                "allowed_updates": [
                    "message"
                ]

            }

            if offset is not None:

                data["offset"] = offset


            response = client.post(

                f"{API_URL}/getUpdates",

                json=data,

                timeout=15

            )

            response.raise_for_status()

            result = response.json()


            if not result.get("ok"):

                print(
                    "GET UPDATES ERROR:",
                    result
                )

                time.sleep(2)

                continue


            updates = result.get(
                "result",
                []
            )


            for update in updates:

                offset = (
                    update["update_id"] + 1
                )

                message = update.get(
                    "message"
                )

                if not message:
                    continue


                chat = message.get(
                    "chat"
                )

                if not chat:
                    continue


                chat_id = chat["id"]

                text = message.get(
                    "text"
                )

                if not text:
                    continue


                text = text.strip()


                print(
                    "MESSAGE:",
                    text
                )


                # ==================================================
                # /start
                # ==================================================

                if text.startswith(
                    "/start"
                ):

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

                    continue


                # ==================================================
                # Handle link
                # ==================================================

                handle_message(

                    chat_id,

                    message["message_id"],

                    text

                )


        except KeyboardInterrupt:

            print(
                "\nBot stopped."
            )

            break


        except Exception as error:

            print(
                "POLLING ERROR:",
                repr(error)
            )

            time.sleep(2)


    client.close()


# ==================================================
# Start
# ==================================================

if __name__ == "__main__":

    main()