import json
import os
from datetime import datetime

DATA_DIR = "data"
USERS_FILE = os.path.join(DATA_DIR, "users.json")


def _ensure_dir():
    os.makedirs(DATA_DIR, exist_ok=True)


def load_all_users() -> dict:
    _ensure_dir()
    if os.path.exists(USERS_FILE):
        try:
            with open(USERS_FILE, "r") as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def save_all_users(data: dict):
    _ensure_dir()
    with open(USERS_FILE, "w") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def get_user(user_id: int) -> dict:
    data = load_all_users()
    uid = str(user_id)
    if uid not in data:
        data[uid] = {
            "user_id": user_id,
            "username": None,
            "first_name": None,
            "phone": None,
            "session_connected": False,
            "tracked_users": [],
            "destination_chat_id": None,
            "destination_name": None,
            "forwarded_cas": [],
            "stats": {
                "total_forwarded": 0,
                "registered_at": datetime.now().isoformat(),
            },
            "state": None,
        }
        save_all_users(data)
    return data[uid]


def update_user(user_id: int, **kwargs):
    data = load_all_users()
    uid = str(user_id)
    if uid not in data:
        get_user(user_id)
        data = load_all_users()
    for key, value in kwargs.items():
        data[uid][key] = value
    save_all_users(data)


def get_connected_users() -> list[dict]:
    data = load_all_users()
    return [u for u in data.values() if u.get("session_connected") and u.get("phone")]


def add_forwarded_ca(user_id: int, ca: str):
    data = load_all_users()
    uid = str(user_id)
    if uid in data:
        cas = data[uid].get("forwarded_cas", [])
        cas.append(ca)
        data[uid]["forwarded_cas"] = cas[-500:]
        data[uid]["stats"]["total_forwarded"] = data[uid]["stats"].get("total_forwarded", 0) + 1
        save_all_users(data)


def is_ca_forwarded(user_id: int, ca: str) -> bool:
    user = get_user(user_id)
    return ca in user.get("forwarded_cas", [])