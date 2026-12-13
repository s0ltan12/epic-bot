import os
import logging
import asyncio
from datetime import time
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from telegram import (
    Update,
    InlineKeyboardButton,
    InlineKeyboardMarkup
)
from telegram.error import Forbidden, TelegramError
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes
)

import database
import epic_games


load_dotenv()

TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
ADMIN_CHAT_ID = os.getenv("ADMIN_CHAT_ID")

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logging.getLogger("httpx").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    database.subscribe(chat_id)

    await update.message.reply_text(
        "🎮 أهلاً بيك في Epic Free Games Bot!\n\n"
        "✅ تم اشتراكك بنجاح في إشعارات الألعاب المجانية.\n\n"
        "/games - عرض الألعاب المجانية\n"
        "/help - المساعدة"
    )


async def subscribe(update: Update, context: ContextTypes.DEFAULT_TYPE):
    database.subscribe(update.effective_chat.id)
    await update.message.reply_text("✅ تم الاشتراك بنجاح!")


async def unsubscribe(update: Update, context: ContextTypes.DEFAULT_TYPE):
    database.unsubscribe(update.effective_chat.id)
    await update.message.reply_text("🔕 تم إلغاء الاشتراك.")


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "🎮 Epic Free Games Bot\n\n"
        "/start - بدء البوت والاشتراك\n"
        "/games - عرض الألعاب المجانية\n"
        "/subscribe - الاشتراك\n"
        "/unsubscribe - إلغاء الاشتراك\n"
        "/help - المساعدة"
    )


async def myid_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        f"Your Telegram Chat ID: {update.effective_chat.id}"
    )


async def games_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message

    await message.reply_text("🔎 جاري جلب الألعاب من Epic Games...")

    try:
        games = await asyncio.to_thread(epic_games.get_free_games)

        games = [g for g in games if g["status"] == "FREE_NOW"]

        if not games:
            await message.reply_text("😕 لا توجد عروض مجانية متاحة حاليًا.")
            return

        await message.reply_text(
            f"🎮 وجدنا {len(games)} عرض مجاني:"
        )

        for game in games[:10]:
            status = (
                "🟢 مجاني الآن"
                if game["status"] == "FREE_NOW"
                else "🟡 مجاني قريبًا"
            )

            caption = (
                f"🎮 {game['title']}\n\n"
                f"{status}\n\n"
                f"📝 {(game.get('description') or '')[:250]}\n\n"
                f"⏳ نهاية العرض: {game['end_date'] or 'غير محدد'}"
            )

            keyboard = InlineKeyboardMarkup([
                [InlineKeyboardButton(
                    "🎁 احصل على اللعبة",
                    url=game["url"]
                )]
            ])

            try:
                if game.get("image"):
                    await message.reply_photo(
                        photo=game["image"],
                        caption=caption[:1024],
                        reply_markup=keyboard
                    )
                else:
                    await message.reply_text(
                        caption[:4000],
                        reply_markup=keyboard
                    )

            except TelegramError:
                logger.exception("Could not send game: %s", game["title"])

    except Exception:
        logger.exception("Games command failed")
        await message.reply_text("❌ حصل خطأ أثناء جلب الألعاب.")


async def check_free_games(context: ContextTypes.DEFAULT_TYPE):
    """Check Epic and notify subscribers about newly free games."""

    logger.info("Starting daily Epic Games check...")

    try:
        games = await asyncio.to_thread(epic_games.get_free_games)
    except Exception:
        logger.exception("Could not fetch Epic offers")
        return

    subscribers = database.get_subscribers()

    if not subscribers:
        logger.info("No subscribers found.")
        return

    for game in games:
        if game.get("status") != "FREE_NOW":
            continue

        game_id = game.get("id")

        if not game_id:
            logger.warning("Skipping game without an ID: %s", game["title"])
            continue

        if database.is_game_sent(game_id):
            continue

        logger.info("New free game found: %s", game["title"])

        caption = (
            f"🎉 لعبة مجانية جديدة على Epic Games!\n\n"
            f"🎮 {game['title']}\n\n"
            f"📝 {(game.get('description') or '')[:250]}\n\n"
            f"⏳ نهاية العرض: {game['end_date'] or 'غير محدد'}"
        )

        keyboard = InlineKeyboardMarkup([
            [InlineKeyboardButton(
                "🎁 احصل على اللعبة مجانًا",
                url=game["url"]
            )]
        ])

        all_delivered = True

        for chat_id in subscribers:
            if database.is_game_sent_to_chat(game_id, chat_id):
                continue

            try:
                if game.get("image"):
                    await context.bot.send_photo(
                        chat_id=chat_id,
                        photo=game["image"],
                        caption=caption[:1024],
                        reply_markup=keyboard
                    )
                else:
                    await context.bot.send_message(
                        chat_id=chat_id,
                        text=caption[:4000],
                        reply_markup=keyboard
                    )

                database.mark_game_sent_to_chat(game_id, chat_id)

            except Forbidden:
                logger.warning("Bot blocked by chat %s", chat_id)
                database.unsubscribe(chat_id)

            except TelegramError:
                all_delivered = False
                logger.exception(
                    "Failed sending %s to chat %s",
                    game["title"],
                    chat_id
                )

        if all_delivered:
            database.mark_game_sent(game_id, game["title"])
            logger.info("Game delivery completed: %s", game["title"])
        else:
            logger.warning(
                "Some deliveries failed for game %s; will retry later",
                game["title"]
            )

    logger.info("Daily Epic Games check completed.")


async def checknow_command(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE
):
    if not ADMIN_CHAT_ID:
        await update.message.reply_text(
            "⚠️ ADMIN_CHAT_ID غير مضبوط في ملف .env"
        )
        return

    if str(update.effective_chat.id) != ADMIN_CHAT_ID.strip():
        await update.message.reply_text("⛔️ الأمر ده مخصص للمسؤول فقط.")
        return

    await update.message.reply_text("🔎 بدأ الفحص اليدوي...")
    await check_free_games(context)
    await update.message.reply_text("✅ انتهى الفحص. راجع سجل التشغيل.")


def main():
    if not TOKEN:
        raise RuntimeError("TELEGRAM_BOT_TOKEN is missing!")

    database.init_db()

    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("subscribe", subscribe))
    app.add_handler(CommandHandler("unsubscribe", unsubscribe))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("myid", myid_command))
    app.add_handler(CommandHandler("games", games_command))
    app.add_handler(CommandHandler("checknow", checknow_command))

    app.job_queue.run_once(
        check_free_games,
        when=10,
        name="initial_epic_check"
    )

    egypt_timezone = ZoneInfo("Africa/Cairo")

    app.job_queue.run_daily(
        check_free_games,
        time=time(19, 0, tzinfo=egypt_timezone),
        name="daily_epic_check"
    )

    logger.info("Epic Free Games Bot is starting...")
    app.run_polling()


if __name__ == "__main__":
    main()
