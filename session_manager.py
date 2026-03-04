import os
import asyncio
import logging
from typing import Optional

from pyrogram import Client, filters
from pyrogram.types import Message
from pyrogram.enums import ChatType
from pyrogram.errors import (
    SessionPasswordNeeded,
    PhoneCodeInvalid,
    PhoneCodeExpired,
    PasswordHashInvalid,
    FloodWait,
    UserDeactivated,
    AuthKeyUnregistered,
)

import pyrogram.utils as pyrogram_utils

from database import get_user, update_user, add_forwarded_ca, is_ca_forwarded
from ca_detector import extract_cas, format_ca_alert

log = logging.getLogger("SessionManager")

_original_get_peer_type = pyrogram_utils.get_peer_type

def _patched_get_peer_type(peer_id: int) -> str:
    try:
        return _original_get_peer_type(peer_id)
    except ValueError:
        if peer_id < 0:
            return "channel"
        raise

pyrogram_utils.get_peer_type = _patched_get_peer_type

SESSIONS_DIR = "sessions"
os.makedirs(SESSIONS_DIR, exist_ok=True)


class UserSession:

    def __init__(self, user_id: int, api_id: int, api_hash: str, bot_instance):
        self.user_id = user_id
        self.api_id = api_id
        self.api_hash = api_hash
        self.bot = bot_instance
        self.client: Optional[Client] = None
        self.running = False
        self._phone_code_hash: Optional[str] = None

    @property
    def session_path(self) -> str:
        return os.path.join(SESSIONS_DIR, f"user_{self.user_id}")

    async def send_code(self, phone: str) -> dict:
        try:
            self.client = Client(
                name=self.session_path,
                api_id=self.api_id,
                api_hash=self.api_hash,
                in_memory=False,
            )
            await self.client.connect()
            sent_code = await self.client.send_code(phone)
            self._phone_code_hash = sent_code.phone_code_hash
            return {"status": "code_sent", "phone_code_hash": sent_code.phone_code_hash}
        except FloodWait as e:
            return {"status": "flood", "seconds": e.value}
        except Exception as e:
            log.error(f"send_code error for user {self.user_id}: {e}")
            return {"status": "error", "message": str(e)}

    async def sign_in(self, phone: str, code: str) -> dict:
        if not self.client:
            return {"status": "error", "message": "No active connection. Start over with /connect."}

        try:
            await self.client.sign_in(
                phone_number=phone,
                phone_code_hash=self._phone_code_hash,
                phone_code=code,
            )
            await self.client.disconnect()
            return {"status": "success"}
        except SessionPasswordNeeded:
            return {"status": "2fa_needed"}
        except PhoneCodeInvalid:
            return {"status": "invalid_code"}
        except PhoneCodeExpired:
            return {"status": "expired_code"}
        except Exception as e:
            log.error(f"sign_in error for user {self.user_id}: {e}")
            return {"status": "error", "message": str(e)}

    async def sign_in_2fa(self, phone: str, password: str) -> dict:
        if not self.client:
            return {"status": "error", "message": "No active connection."}

        try:
            await self.client.check_password(password)
            await self.client.disconnect()
            return {"status": "success"}
        except PasswordHashInvalid:
            return {"status": "wrong_password"}
        except Exception as e:
            log.error(f"2fa error for user {self.user_id}: {e}")
            return {"status": "error", "message": str(e)}

    async def start_monitoring(self):
        if self.running:
            return

        user_data = get_user(self.user_id)
        if not user_data.get("session_connected"):
            return

        try:
            self.client = Client(
                name=self.session_path,
                api_id=self.api_id,
                api_hash=self.api_hash,
            )

            @self.client.on_message(
                (filters.group | filters.channel) & ~filters.me & filters.text
            )
            async def on_group_message(client: Client, message: Message):
                try:
                    await self._handle_message(message)
                except Exception as e:
                    log.error(f"[User {self.user_id}] Handler error: {e}")

            await self.client.start()
            self.running = True
            log.info(f"Session started for user {self.user_id}")

        except (UserDeactivated, AuthKeyUnregistered) as e:
            log.error(f"Session invalid for user {self.user_id}: {e}")
            update_user(self.user_id, session_connected=False)
            self.running = False
        except Exception as e:
            log.error(f"Failed to start session for user {self.user_id}: {e}")
            self.running = False

    async def stop_monitoring(self):
        if self.client and self.running:
            try:
                await self.client.stop()
            except Exception:
                pass
            self.running = False
            log.info(f"Session stopped for user {self.user_id}")

    async def _handle_message(self, message: Message):
        if not message.from_user or not message.from_user.username:
            return

        user_data = get_user(self.user_id)
        tracked = user_data.get("tracked_users", [])
        destination = user_data.get("destination_chat_id")

        if not tracked or not destination:
            return

        sender_username = message.from_user.username.lower()
        if sender_username not in tracked:
            return

        cas = extract_cas(message.text or "")
        if not cas:
            return

        group_name = "Unknown"
        if message.chat:
            group_name = message.chat.title or message.chat.first_name or "Unknown"

        for ca in cas:
            if is_ca_forwarded(self.user_id, ca):
                continue

            alert = format_ca_alert(
                ca=ca,
                sender_username=sender_username,
                sender_name=message.from_user.first_name or sender_username,
                group_name=group_name,
                original_text=message.text or "",
            )

            try:
                await self.bot.send_message(
                    chat_id=destination,
                    text=alert,
                    parse_mode="Markdown",
                    disable_web_page_preview=True,
                )
                add_forwarded_ca(self.user_id, ca)
                log.info(f"[User {self.user_id}] Forwarded CA {ca[:16]}... from @{sender_username} in '{group_name}'")
            except Exception as e:
                log.error(f"[User {self.user_id}] Forward error: {e}")


class SessionPool:

    def __init__(self, api_id: int, api_hash: str, bot_instance):
        self.api_id = api_id
        self.api_hash = api_hash
        self.bot = bot_instance
        self.sessions: dict[int, UserSession] = {}

    def get_session(self, user_id: int) -> UserSession:
        if user_id not in self.sessions:
            self.sessions[user_id] = UserSession(
                user_id=user_id,
                api_id=self.api_id,
                api_hash=self.api_hash,
                bot_instance=self.bot,
            )
        return self.sessions[user_id]

    async def start_all_sessions(self):
        from database import get_connected_users
        connected = get_connected_users()
        log.info(f"Starting {len(connected)} user sessions...")

        for user_data in connected:
            user_id = user_data["user_id"]
            session = self.get_session(user_id)
            try:
                await session.start_monitoring()
            except Exception as e:
                log.error(f"Failed to start session for {user_id}: {e}")

    async def stop_all_sessions(self):
        for session in self.sessions.values():
            await session.stop_monitoring()