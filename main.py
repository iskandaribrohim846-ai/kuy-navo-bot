
import os
import asyncio
import logging
import tempfile

from pathlib import Path
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    CallbackQueryHandler, ContextTypes, filters
)

logging.basicConfig(level=logging.INFO)

TOKEN = os.getenv("9046768547:AAHelmX8GPeCtsL7LCQqagjYoQtXp44s4-8")

EFFECTS = {
    "slowed": ("🐢 Slowed", "atempo=0.8"),
    "slowed_reverb": ("🌙 Slowed + Reverb", "atempo=0.8,aecho=0.8:0.88:60:0.35"),
    "concert": ("🏛 Concert Hall", "aecho=0.8:0.9:100:0.5"),
    "reverb": ("🎧 Reverb", "aecho=0.8:0.88:60:0.4"),
    "nightcore": ("⚡ Nightcore", "atempo=1.2"),
    "bass": ("🔊 Bass Boost", "equalizer=f=100:width_type=h:width=200:g=8"),
}


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = [
        [InlineKeyboardButton("🔎 Musiqa qidirish", callback_data="search")],
        [InlineKeyboardButton("🎛 Audio effektlar", callback_data="effects")],
        [InlineKeyboardButton("ℹ️ Yordam", callback_data="help")]
    ]

    await update.message.reply_text(
        "🎧 KUY NAVO BOT\n\n"
        "Qo‘shiq nomini yuboring yoki audio fayl tashlang!",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )


async def search_music(query):
    import aiohttp

    url = "https://itunes.apple.com/search"
    params = {
        "term": query,
        "media": "music",
        "entity": "song",
        "limit": 5
    }

    async with aiohttp.ClientSession() as session:
        async with session.get(url, params=params) as response:
            response.raise_for_status()
            return await response.json()


async def music_search(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.message.text.strip()
    msg = await update.message.reply_text("🔎 Qidirilmoqda...")

    try:
        data = await search_music(query)
        results = data.get("results", [])

        if not results:
            await msg.edit_text("😔 Qo‘shiq topilmadi.")
            return

        await msg.delete()

        for track in results:
            name = track.get("trackName", "Noma'lum")
            artist = track.get("artistName", "Noma'lum")
            preview = track.get("previewUrl")
            link = track.get("trackViewUrl")

            keyboard = []
            if preview:
                keyboard.append([
                    InlineKeyboardButton("▶️ Tinglash", url=preview)
                ])
            if link:
                keyboard.append([
                    InlineKeyboardButton("🍎 Apple Music", url=link)
                ])

            await update.message.reply_text(
                f"🎵 {name}\n🎤 {artist}",
                reply_markup=InlineKeyboardMarkup(keyboard) if keyboard else None
            )

    except Exception:
        logging.exception("Search error")
        await msg.edit_text("Qidirishda xatolik yuz berdi.")


async def receive_audio(update: Update, context: ContextTypes.DEFAULT_TYPE):
    audio = update.message.audio or update.message.document

    if not audio:
        return

    if audio.file_size and audio.file_size > 20 * 1024 * 1024:
        await update.message.reply_text("Audio hajmi 20 MB dan oshmasin.")
        return

    if update.message.document:
        mime = update.message.document.mime_type or ""
        if not mime.startswith("audio/"):
            await update.message.reply_text("Iltimos, audio fayl yuboring.")
            return

    with tempfile.NamedTemporaryFile(delete=False, suffix=".mp3") as f:
        input_path = f.name

    try:
        tg_file = await audio.get_file()
        await tg_file.download_to_drive(input_path)

        context.user_data["audio_path"] = input_path

        keyboard = [
            [InlineKeyboardButton("🐢 Slowed", callback_data="fx_slowed"),
             InlineKeyboardButton("🌙 Slowed + Reverb", callback_data="fx_slowed_reverb")],
            [InlineKeyboardButton("🏛 Concert Hall", callback_data="fx_concert"),
             InlineKeyboardButton("🎧 Reverb", callback_data="fx_reverb")],
            [InlineKeyboardButton("⚡ Nightcore", callback_data="fx_nightcore"),
             InlineKeyboardButton("🔊 Bass Boost", callback_data="fx_bass")]
        ]

        await update.message.reply_text(
            "🎛 Audio qabul qilindi!\n\nQaysi effektni tanlaysiz?",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

    except Exception:
        logging.exception("Audio download error")
        await update.message.reply_text("Audio faylni olishda xatolik.")

        Path(input_path).unlink(missing_ok=True)


async def process_effect(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    effect_id = query.data.replace("fx_", "")
    input_path = context.user_data.get("audio_path")

    if not input_path or not Path(input_path).exists():
        await query.message.reply_text("Avval audio fayl yuboring.")
        return

    effect = EFFECTS.get(effect_id)
    if not effect:
        return

    await query.message.reply_text("⏳ Audio qayta ishlanmoqda...")

    output_path = input_path + "_edited.mp3"

    try:
        process = await asyncio.create_subprocess_exec(
            "ffmpeg", "-y",
            "-i", input_path,
            "-af", effect[1],
            "-b:a", "192k",
            output_path,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE
        )

        _, error = await process.communicate()

        if process.returncode != 0:
            logging.error(error.decode(errors="replace")[-1500:])
            raise RuntimeError("FFmpeg error")

        with open(output_path, "rb") as audio:
            await query.message.reply_audio(
                audio=audio,
                title=effect[0]
            )

    except Exception:
        logging.exception("Audio processing error")
        await query.message.reply_text("Audio qayta ishlashda xatolik.")

    finally:
        Path(input_path).unlink(missing_ok=True)
        Path(output_path).unlink(missing_ok=True)
        context.user_data.pop("audio_path", None)


async def buttons(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if query.data.startswith("fx_"):
        await process_effect(update, context)
        return

    if query.data == "search":
        await query.message.reply_text("🔎 Qo‘shiq nomini yozing.")

    elif query.data == "effects":
        await query.message.reply_text("🎛 Effekt ishlatish uchun audio fayl yuboring.")

    elif query.data == "help":
        await query.message.reply_text(
            "🎵 Qo‘shiq qidirish uchun nomini yozing.\n"
            "🎛 Effekt uchun MP3 yoki audio yuboring."
        )


def main():
    if not TOKEN:
        raise RuntimeError("BOT_TOKEN topilmadi!")

    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(buttons))
    app.add_handler(
        MessageHandler(filters.AUDIO | filters.Document.ALL, receive_audio)
    )
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, music_search)
    )

    app.run_polling()


if __name__ == "__main__":
    main()
