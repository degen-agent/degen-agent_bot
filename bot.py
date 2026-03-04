import asyncio
try:
    asyncio.get_event_loop()
except RuntimeError:
    asyncio.set_event_loop(asyncio.new_event_loop())
import os
import logging
from dotenv import load_dotenv
load_dotenv()
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, BotCommand
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    ContextTypes,
    filters,
)

from database import get_user, update_user, load_all_users
from session_manager import SessionPool

BOT_TOKEN = os.getenv("BOT_TOKEN", "")
API_ID = int(os.getenv("API_ID", "0"))
API_HASH = os.getenv("API_HASH", "")

logging.basicConfig(
    format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
    level=logging.INFO,
)
log = logging.getLogger("DegenAgent")

pool: SessionPool = None


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    user_data = get_user(user.id)
    update_user(user.id, username=user.username, first_name=user.first_name)

    connected = user_data.get("session_connected", False)
    status_icon = "🟢" if connected else "🔴"
    status_text = "Connected" if connected else "Not connected"

    kb = []
    if not connected:
        kb.append([InlineKeyboardButton("🔗 Connect Account", callback_data="start_connect")])
    else:
        kb.append([InlineKeyboardButton("➕ Add Callers", callback_data="help_add")])
        kb.append([InlineKeyboardButton("📋 My Callers", callback_data="do_list")])
        kb.append([InlineKeyboardButton("🎯 Set Destination", callback_data="help_dest")])
    kb.append([InlineKeyboardButton("❓ Help", callback_data="do_help")])

    await update.message.reply_text(
        f"⚡ **Degen Agent**\n\n"
        f"Hey {user.first_name}! I track crypto callers across all your "
        f"Telegram groups and forward their CAs to you automatically.\n\n"
        f"**Account:** {status_icon} {status_text}\n\n"
        f"{'🔗 Connect your account to get started!' if not connected else '✅ You are all set! Add callers to start tracking.'}",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup(kb),
    )


async def cmd_connect(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_data = get_user(update.effective_user.id)
    if user_data.get("session_connected"):
        await update.message.reply_text(
            "✅ **Already connected!**\n\n"
            "Your account is active and monitoring.\n"
            "Use `/disconnect` to remove the connection.",
            parse_mode="Markdown",
        )
        return

    update_user(update.effective_user.id, state="waiting_phone")
    await update.message.reply_text(
        "🔗 **Connect Your Account**\n\n"
        "To monitor your groups, I need to connect to your Telegram account.\n\n"
        "📱 **Send your phone number** (with country code)\n"
        "Example: `+5541999999999`\n\n"
        "🔒 _Your number is only used to create a session. "
        "We never store your password or access your private messages._",
        parse_mode="Markdown",
    )


async def cmd_disconnect(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    user_data = get_user(user_id)

    if not user_data.get("session_connected"):
        await update.message.reply_text("⚠️ No active connection.")
        return

    if pool:
        session = pool.sessions.get(user_id)
        if session:
            await session.stop_monitoring()

    update_user(user_id, session_connected=False, phone=None, state=None)

    session_file = f"sessions/user_{user_id}.session"
    if os.path.exists(session_file):
        os.remove(session_file)

    await update.message.reply_text(
        "🔌 **Disconnected.**\n\nYour session has been removed. Use `/connect` to reconnect anytime.",
        parse_mode="Markdown",
    )


async def cmd_add(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_data = get_user(update.effective_user.id)

    if not user_data.get("session_connected"):
        await update.message.reply_text("⚠️ **Connect first!**\nUse `/connect` to link your account.", parse_mode="Markdown")
        return

    if not context.args:
        await update.message.reply_text(
            "**Usage:** `/add @user1 @user2 @user3`\n\nExample:\n`/add @WhaleCaller @GemHunter @AlphaSniper`",
            parse_mode="Markdown",
        )
        return

    tracked = user_data.get("tracked_users", [])
    added, already = [], []

    for arg in context.args:
        username = arg.lstrip("@").lower().strip()
        if not username:
            continue
        if username in tracked:
            already.append(username)
        else:
            tracked.append(username)
            added.append(username)

    update_user(update.effective_user.id, tracked_users=tracked)

    msg = ""
    if added:
        msg += f"✅ **Added:** {', '.join(f'@{u}' for u in added)}\n"
    if already:
        msg += f"⚠️ **Already tracked:** {', '.join(f'@{u}' for u in already)}\n"
    msg += f"\n📊 **Total tracked:** {len(tracked)} callers"
    await update.message.reply_text(msg, parse_mode="Markdown")


async def cmd_remove(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await update.message.reply_text("**Usage:** `/remove @user1`\n**Remove all:** `/remove all`", parse_mode="Markdown")
        return

    user_data = get_user(update.effective_user.id)
    tracked = user_data.get("tracked_users", [])

    if context.args[0].lower() == "all":
        update_user(update.effective_user.id, tracked_users=[])
        await update.message.reply_text(f"🗑 **Removed all {len(tracked)} callers.**", parse_mode="Markdown")
        return

    removed, not_found = [], []
    for arg in context.args:
        username = arg.lstrip("@").lower().strip()
        if username in tracked:
            tracked.remove(username)
            removed.append(username)
        else:
            not_found.append(username)

    update_user(update.effective_user.id, tracked_users=tracked)

    msg = ""
    if removed:
        msg += f"✅ **Removed:** {', '.join(f'@{u}' for u in removed)}\n"
    if not_found:
        msg += f"⚠️ **Not found:** {', '.join(f'@{u}' for u in not_found)}\n"
    await update.message.reply_text(msg, parse_mode="Markdown")


async def cmd_list(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_data = get_user(update.effective_user.id)
    tracked = user_data.get("tracked_users", [])
    dest = user_data.get("destination_name") or "Not set"

    if not tracked:
        await update.message.reply_text("📋 **No callers tracked yet.**\n\nUse `/add @username` to start!", parse_mode="Markdown")
        return

    user_list = "\n".join(f"  • @{u}" for u in tracked)
    await update.message.reply_text(f"📋 **Tracked Callers ({len(tracked)}):**\n\n{user_list}\n\n🎯 **Destination:** {dest}", parse_mode="Markdown")


async def cmd_chatid(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat = update.effective_chat
    if chat.type in ["group", "supergroup"]:
        await update.message.reply_text(
            f"📋 **Chat ID for this group:**\n\n`{chat.id}`\n\nNow go to the bot DM and send:\n`/setdest {chat.id}`",
            parse_mode="Markdown",
        )
    else:
        await update.message.reply_text("⚠️ Use this command in a **group**, not in DM.", parse_mode="Markdown")


async def cmd_setdest(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    user_data = get_user(user_id)

    if not user_data.get("session_connected"):
        await update.message.reply_text("⚠️ **Connect first!**\nUse `/connect` to link your account.", parse_mode="Markdown")
        return

    chat = update.effective_chat

    if chat.type in ["group", "supergroup"]:
        update_user(user_id, destination_chat_id=chat.id, destination_name=chat.title or str(chat.id))
        await update.message.reply_text(
            f"✅ **Destination set!**\n\n🎯 **{chat.title}** (`{chat.id}`)\n\nAll detected CAs will be forwarded here.",
            parse_mode="Markdown",
        )
        return

    if context.args:
        try:
            chat_id = int(context.args[0])
            update_user(user_id, destination_chat_id=chat_id, destination_name=str(chat_id))
            await update.message.reply_text(f"✅ **Destination set to** `{chat_id}`", parse_mode="Markdown")
            return
        except ValueError:
            pass

    await update.message.reply_text(
        "🎯 **Set Destination**\n\n1️⃣ Add the bot to your group\n2️⃣ Send `/chatid` in the group to get the ID\n3️⃣ Come back here and send:\n`/setdest -1001234567890`\n\nOr send `/setdest` here to receive CAs in this DM.",
        parse_mode="Markdown",
    )


async def cmd_status(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_data = get_user(update.effective_user.id)
    connected = user_data.get("session_connected", False)
    tracked = len(user_data.get("tracked_users", []))
    dest = user_data.get("destination_name") or "Not set"
    total = user_data.get("stats", {}).get("total_forwarded", 0)

    is_active = connected and tracked > 0 and user_data.get("destination_chat_id")
    status = "🟢 Active — Monitoring" if is_active else "🔴 Incomplete setup"

    await update.message.reply_text(
        f"📊 **Degen Agent — Status**\n━━━━━━━━━━━━━━━━━━━━━━\n⚡ **Status:** {status}\n🔗 **Account:** {'Connected' if connected else 'Not connected'}\n👥 **Tracked callers:** {tracked}\n🎯 **Destination:** {dest}\n📨 **CAs forwarded:** {total}\n━━━━━━━━━━━━━━━━━━━━━━",
        parse_mode="Markdown",
    )


async def cmd_help(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "📖 **Degen Agent — Commands**\n\n**Account:**\n`/connect` — Link your Telegram account\n`/disconnect` — Remove connection\n\n**Tracking:**\n`/add @user1 @user2` — Track callers\n`/remove @user1` — Stop tracking\n`/remove all` — Clear all callers\n`/list` — Show tracked callers\n\n**Destination:**\n`/chatid` — Get group chat ID (use in group)\n`/setdest [id]` — Set CA delivery location\n\n**Info:**\n`/status` — Check bot status\n`/help` — This message",
        parse_mode="Markdown",
    )


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not update.message or not update.message.text:
        return
    if update.effective_chat.type != "private":
        return

    user_id = update.effective_user.id
    text = update.message.text.strip()
    user_data = get_user(user_id)
    state = user_data.get("state")

    if not state:
        return

    if state == "waiting_phone":
        phone = text.replace(" ", "").replace("-", "")
        if not phone.startswith("+"):
            phone = "+" + phone

        if len(phone) < 10 or not phone[1:].isdigit():
            await update.message.reply_text("❌ Invalid number. Send with country code:\nExample: `+5541999999999`", parse_mode="Markdown")
            return

        await update.message.reply_text("⏳ Sending verification code...")
        update_user(user_id, phone=phone, state="waiting_code")

        session = pool.get_session(user_id)
        result = await session.send_code(phone)

        if result["status"] == "code_sent":
            await update.message.reply_text(
                "✅ **Code sent!**\n\n📱 Check your Telegram for the verification code.\n\n⚠️ **IMPORTANT:** Telegram will BLOCK the login if you paste the code directly. You MUST separate the digits!\n\n**Send the code like this:**\n`4 6 3 6 5` or `4-6-3-6-5`\n\n❌ WRONG: `46365`\n✅ RIGHT: `4 6 3 6 5`\n\n_If you have 2FA, you'll be asked for your password next._",
                parse_mode="Markdown",
            )
        elif result["status"] == "flood":
            update_user(user_id, state=None)
            await update.message.reply_text(f"⏳ **Rate limited.** Try again in {result.get('seconds', 60)} seconds.", parse_mode="Markdown")
        else:
            update_user(user_id, state=None)
            await update.message.reply_text(f"❌ **Error:** {result.get('message', 'Unknown error')}\nTry again with `/connect`", parse_mode="Markdown")

    elif state == "waiting_code":
        code = text.replace(" ", "").replace("-", "").replace(".", "").replace("/", "")
        phone = user_data.get("phone")

        if not phone:
            update_user(user_id, state=None)
            await update.message.reply_text("❌ Session lost. Use `/connect` again.", parse_mode="Markdown")
            return

        await update.message.reply_text("⏳ Verifying...")
        session = pool.get_session(user_id)
        result = await session.sign_in(phone, code)

        if result["status"] == "success":
            update_user(user_id, session_connected=True, state=None)
            await session.start_monitoring()
            await update.message.reply_text("🎉 **Connected successfully!**\n\nYour account is now linked.\n\n**Next steps:**\n1️⃣ `/add @username` — Track callers\n2️⃣ `/setdest` — Set where to receive CAs", parse_mode="Markdown")
        elif result["status"] == "2fa_needed":
            update_user(user_id, state="waiting_2fa")
            await update.message.reply_text("🔐 **2FA Password Required**\n\nSend your Two-Factor Authentication password.\n\n🔒 _Your password is used once and never stored._", parse_mode="Markdown")
        elif result["status"] == "invalid_code":
            await update.message.reply_text("❌ **Invalid code.** Try again:", parse_mode="Markdown")
        elif result["status"] == "expired_code":
            update_user(user_id, state=None)
            await update.message.reply_text("❌ **Code expired.** Use `/connect` to get a new one.", parse_mode="Markdown")
        else:
            update_user(user_id, state=None)
            await update.message.reply_text(f"❌ **Error:** {result.get('message', 'Unknown')}\nTry `/connect` again.", parse_mode="Markdown")

    elif state == "waiting_2fa":
        phone = user_data.get("phone")
        session = pool.get_session(user_id)
        result = await session.sign_in_2fa(phone, text)

        if result["status"] == "success":
            update_user(user_id, session_connected=True, state=None)
            await session.start_monitoring()
            await update.message.reply_text("🎉 **Connected with 2FA!**\n\n**Next:** `/add @username` then `/setdest`", parse_mode="Markdown")
        elif result["status"] == "wrong_password":
            await update.message.reply_text("❌ **Wrong password.** Try again:", parse_mode="Markdown")
        else:
            update_user(user_id, state=None)
            await update.message.reply_text(f"❌ **Error:** {result.get('message', 'Unknown')}\nUse `/connect` to start over.", parse_mode="Markdown")


async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()

    if q.data == "start_connect":
        update_user(q.from_user.id, state="waiting_phone")
        await q.edit_message_text("🔗 **Connect Your Account**\n\n📱 **Send your phone number** (with country code)\nExample: `+5541999999999`\n\n🔒 _Used only to create a monitoring session._", parse_mode="Markdown")
    elif q.data == "help_add":
        await q.edit_message_text("➕ **Add Callers**\n\nSend: `/add @username1 @username2`\n\nExample:\n`/add @WhaleCaller @GemHunter @AlphaSniper`", parse_mode="Markdown")
    elif q.data == "help_dest":
        await q.edit_message_text("🎯 **Set Destination**\n\n1️⃣ Add the bot to your group\n2️⃣ Send `/chatid` in the group\n3️⃣ Copy the ID and send here:\n`/setdest -1001234567890`", parse_mode="Markdown")
    elif q.data == "do_list":
        user_data = get_user(q.from_user.id)
        tracked = user_data.get("tracked_users", [])
        dest = user_data.get("destination_name") or "Not set"
        if not tracked:
            text = "📋 **No callers tracked yet.**\nUse `/add @username` to start!"
        else:
            user_list = "\n".join(f"  • @{u}" for u in tracked)
            text = f"📋 **Tracked ({len(tracked)}):**\n\n{user_list}\n\n🎯 **Destination:** {dest}"
        await q.edit_message_text(text, parse_mode="Markdown")
    elif q.data == "do_help":
        await q.edit_message_text("📖 **Commands**\n\n`/connect` — Link account\n`/add @user` — Track callers\n`/remove @user` — Stop tracking\n`/list` — View callers\n`/chatid` — Get group ID (in group)\n`/setdest [id]` — Set destination\n`/status` — Check status\n`/help` — Full help", parse_mode="Markdown")


async def post_init(application: Application):
    global pool
    pool = SessionPool(api_id=API_ID, api_hash=API_HASH, bot_instance=application.bot)
    await pool.start_all_sessions()
    await application.bot.set_my_commands([
        BotCommand("start", "Start the bot"),
        BotCommand("connect", "Connect your Telegram account"),
        BotCommand("add", "Track callers (@user1 @user2)"),
        BotCommand("remove", "Stop tracking a caller"),
        BotCommand("list", "Show tracked callers"),
        BotCommand("setdest", "Set CA destination (use chat ID)"),
        BotCommand("chatid", "Get this group's chat ID"),
        BotCommand("status", "Check bot status"),
        BotCommand("help", "Show commands"),
        BotCommand("disconnect", "Remove account connection"),
    ])
    log.info("Degen Agent initialized. All sessions started.")


def main():
    if not BOT_TOKEN or not API_ID or not API_HASH:
        print("Set BOT_TOKEN, API_ID, API_HASH environment variables.")
        return

    from telegram.request import HTTPXRequest
    request = HTTPXRequest(connect_timeout=20.0, read_timeout=40.0, write_timeout=40.0, pool_timeout=10.0)
    app = Application.builder().token(BOT_TOKEN).request(request).post_init(post_init).build()

    app.add_handler(CommandHandler("start", cmd_start, filters.ChatType.PRIVATE))
    app.add_handler(CommandHandler("connect", cmd_connect, filters.ChatType.PRIVATE))
    app.add_handler(CommandHandler("disconnect", cmd_disconnect, filters.ChatType.PRIVATE))
    app.add_handler(CommandHandler("add", cmd_add))
    app.add_handler(CommandHandler("remove", cmd_remove))
    app.add_handler(CommandHandler("list", cmd_list))
    app.add_handler(CommandHandler("setdest", cmd_setdest))
    app.add_handler(CommandHandler("chatid", cmd_chatid))
    app.add_handler(CommandHandler("status", cmd_status))
    app.add_handler(CommandHandler("help", cmd_help))
    app.add_handler(CallbackQueryHandler(button_handler))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND & filters.ChatType.PRIVATE, handle_text))

    print("Degen Agent running!")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()