#!/usr/bin/env python3
"""
ZYPHRAGEN — Premium Generator & Tools
Created by @nelzryzz
Render Web Service Edition
"""

import os
import re
import time
import json
import uuid
import base64
import random
import string
import threading
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Tuple

import requests
import telebot
from telebot import types
from flask import Flask, jsonify

# ============================================================
# CONFIG
# ============================================================

BOT_TOKEN = os.getenv("BOT_TOKEN")

ADMIN_IDS = [7842341917]

OWNER_USERNAME = "@nelzryzz"
CREDIT = "Created by @nelzryzz"

KEY_PREFIX = "ZYG"
DEFAULT_KEY_HOURS = 1

FLOOD_COOLDOWN = 1.2
MAX_BROADCAST = 600
MAX_DOWNLOAD_MB = 50

LINES_PER_GEN = 1000
GEN_COOLDOWN = 600

# ============================================================
# PATHS
# ============================================================

BASE_DIR = Path(__file__).resolve().parent

DATA_DIR = BASE_DIR / "data"
STOCK_DIR = DATA_DIR / "stock"
RESULTS_DIR = DATA_DIR / "results"

USERS_FILE = DATA_DIR / "users.json"
KEYS_FILE = DATA_DIR / "keys.json"
COOLDOWN_FILE = DATA_DIR / "cooldowns.json"

DATA_DIR.mkdir(parents=True, exist_ok=True)
STOCK_DIR.mkdir(parents=True, exist_ok=True)
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

# ============================================================
# CATEGORIES
# ============================================================

CATEGORIES = {
    "amazon": {
        "name": "AMAZON",
        "file": "amazon.txt",
    },
    "spotify": {
        "name": "SPOTIFY",
        "file": "spotify.txt",
    },
    "netflix": {
        "name": "NETFLIX",
        "file": "netflix.txt",
    },
    "garena": {
        "name": "GARENA",
        "file": "garena.txt",
    },
    "garenaa": {
        "name": "GARENAA",
        "file": "garenaa.txt",
    },
    "steam": {
        "name": "STEAM",
        "file": "steam.txt",
    },
    "discord": {
        "name": "DISCORD",
        "file": "discord.txt",
    },
    "raw": {
        "name": "RAW",
        "file": "raw.txt",
    },
    "clean": {
        "name": "CLEAN",
        "file": "clean.txt",
    },
}

for category in CATEGORIES.values():
    (STOCK_DIR / category["file"]).touch(exist_ok=True)

# ============================================================
# FLASK / RENDER WEB SERVICE
# ============================================================

app = Flask(__name__)


@app.route("/")
def home():
    return jsonify({
        "status": "online",
        "service": "ZyphraGen",
        "owner": OWNER_USERNAME,
        "credit": CREDIT,
        "version": "1.0.0",
    })


@app.route("/health")
def health():
    return jsonify({
        "status": "healthy",
        "service": "ZyphraGen",
    }), 200


@app.route("/api/status")
def api_status():
    return jsonify({
        "online": True,
        "bot": "ZyphraGen",
        "owner": OWNER_USERNAME,
        "time": datetime.now().isoformat(),
    })


# ============================================================
# TELEGRAM
# ============================================================

if not BOT_TOKEN:
    raise RuntimeError(
        "BOT_TOKEN environment variable is missing. "
        "Add BOT_TOKEN in Render Environment Variables."
    )

bot = telebot.TeleBot(
    BOT_TOKEN,
    parse_mode="HTML"
)

_lock = threading.Lock()

user_state: Dict[int, dict] = {}
flood_last: Dict[int, float] = {}

active_jobs: Dict[str, dict] = {}

# ============================================================
# STORAGE
# ============================================================


def _load_json(path: Path, default):
    if not path.exists():
        return default

    try:
        with open(path, "r", encoding="utf-8") as file:
            return json.load(file)
    except Exception:
        return default


def _save_json(path: Path, data):
    with _lock:
        with open(path, "w", encoding="utf-8") as file:
            json.dump(
                data,
                file,
                indent=2,
                ensure_ascii=False
            )


def get_users():
    return _load_json(USERS_FILE, {})


def save_users(users):
    _save_json(USERS_FILE, users)


def get_keys():
    return _load_json(KEYS_FILE, {})


def save_keys(keys):
    _save_json(KEYS_FILE, keys)


def get_cooldowns():
    return _load_json(COOLDOWN_FILE, {})


def save_cooldowns(data):
    _save_json(COOLDOWN_FILE, data)


# ============================================================
# HELPERS
# ============================================================


def credit_footer():
    return f"\n\n<code>{CREDIT}</code>"


def is_admin(uid: int):
    return uid in ADMIN_IDS


def flood_ok(uid: int):

    now = time.time()
    last = flood_last.get(uid, 0)

    if now - last < FLOOD_COOLDOWN:
        return False

    flood_last[uid] = now

    return True


def ensure_user(uid: int, username: str = None):

    users = get_users()
    suid = str(uid)

    if suid not in users:

        users[suid] = {
            "username": username or "",
            "role": "USER",
            "access_until": 0,
            "access_key": None,
            "generations": 0,
            "last_gen": None,
            "last_active": datetime.now().isoformat(),
            "history": [],
        }

        save_users(users)

    else:

        changed = False

        if username:
            users[suid]["username"] = username
            changed = True

        users[suid]["last_active"] = datetime.now().isoformat()

        if changed:
            save_users(users)

    return users[suid]


def has_premium(uid: int):

    if is_admin(uid):
        return True

    user = ensure_user(uid)

    return time.time() < user.get(
        "access_until",
        0
    )


def premium_left(uid: int):

    if is_admin(uid):
        return "∞"

    user = ensure_user(uid)

    seconds = int(
        user.get("access_until", 0)
        - time.time()
    )

    if seconds <= 0:
        return "0"

    minutes, seconds = divmod(
        seconds,
        60
    )

    hours, minutes = divmod(
        minutes,
        60
    )

    if hours:
        return f"{hours}h {minutes}m"

    return f"{minutes}m"


# ============================================================
# STOCK
# ============================================================


def stock_count(category: str):

    path = STOCK_DIR / CATEGORIES[category]["file"]

    if not path.exists():
        return 0

    with open(
        path,
        "r",
        encoding="utf-8",
        errors="ignore"
    ) as file:

        return sum(
            1
            for line in file
            if line.strip()
        )


def read_stock_lines(
    category: str,
    amount: int
):

    path = STOCK_DIR / CATEGORIES[category]["file"]

    if not path.exists():
        return []

    with _lock:

        with open(
            path,
            "r",
            encoding="utf-8",
            errors="ignore"
        ) as file:

            lines = [
                line.strip()
                for line in file
                if line.strip()
            ]

        if not lines:
            return []

        selected = lines[:amount]
        remaining = lines[amount:]

        with open(
            path,
            "w",
            encoding="utf-8"
        ) as file:

            if remaining:
                file.write(
                    "\n".join(remaining)
                    + "\n"
                )

    return selected


def add_stock_lines(
    category: str,
    lines: List[str]
):

    path = STOCK_DIR / CATEGORIES[category]["file"]

    with _lock:

        existing = set()

        if path.exists():

            with open(
                path,
                "r",
                encoding="utf-8",
                errors="ignore"
            ) as file:

                existing = {
                    line.strip()
                    for line in file
                    if line.strip()
                }

        added = 0
        skipped = 0
        new_lines = []

        for line in lines:

            line = line.strip()

            if not line:
                continue

            if line in existing:

                skipped += 1

            else:

                existing.add(line)
                new_lines.append(line)
                added += 1

        if new_lines:

            with open(
                path,
                "a",
                encoding="utf-8"
            ) as file:

                file.write(
                    "\n".join(new_lines)
                    + "\n"
                )

    return added, skipped


# ============================================================
# KEYS
# ============================================================


def generate_key(
    hours: int = DEFAULT_KEY_HOURS
):

    def part():
        return "".join(
            random.choices(
                string.ascii_uppercase
                + string.digits,
                k=4
            )
        )

    key = (
        f"{KEY_PREFIX}-"
        f"{part()}-"
        f"{part()}-"
        f"{part()}"
    )

    keys = get_keys()

    keys[key] = {
        "hours": hours,
        "created": datetime.now().isoformat(),
        "used_by": None,
        "used_at": None,
        "active": True,
    }

    save_keys(keys)

    return key


# ============================================================
# KEYBOARDS
# ============================================================


def main_keyboard(uid):

    kb = types.ReplyKeyboardMarkup(
        row_width=2,
        resize_keyboard=True
    )

    if has_premium(uid):

        kb.add(
            types.KeyboardButton(
                "📊 GENERATE DATABASE"
            ),
            types.KeyboardButton(
                "👤 MY ACCOUNT"
            ),
            types.KeyboardButton(
                "🛠 TOOLS"
            ),
            types.KeyboardButton(
                "ℹ️ HELP & GUIDE"
            ),
        )

    else:

        kb.add(
            types.KeyboardButton(
                "🔑 REDEEM KEY"
            ),
            types.KeyboardButton(
                "ℹ️ HELP & GUIDE"
            ),
            types.KeyboardButton(
                "👤 MY ACCOUNT"
            ),
        )

    if is_admin(uid):

        kb.add(
            types.KeyboardButton(
                "👑 ADMIN PANEL"
            )
        )

    return kb


def tools_keyboard():

    kb = types.ReplyKeyboardMarkup(
        row_width=2,
        resize_keyboard=True
    )

    kb.add(
        types.KeyboardButton(
            "🔗 URL REMOVER"
        ),
        types.KeyboardButton(
            "🧹 DUP CLEANER"
        ),
        types.KeyboardButton(
            "🔐 PY ENCRYPTOR"
        ),
        types.KeyboardButton(
            "📎 MERGE FILES"
        ),
        types.KeyboardButton(
            "✂ SPLIT FILE"
        ),
        types.KeyboardButton(
            "📥 DOWNLOAD TOOL"
        ),
        types.KeyboardButton(
            "📡 MONITOR"
        ),
        types.KeyboardButton(
            "⬅ MAIN MENU"
        ),
    )

    return kb


def category_keyboard():

    kb = types.ReplyKeyboardMarkup(
        row_width=2,
        resize_keyboard=True
    )

    buttons = [
        types.KeyboardButton(
            category["name"]
        )
        for category in CATEGORIES.values()
    ]

    for index in range(
        0,
        len(buttons),
        2
    ):

        kb.add(
            *buttons[index:index + 2]
        )

    kb.add(
        types.KeyboardButton(
            "⬅ CANCEL"
        )
    )

    return kb


def account_keyboard():

    kb = types.ReplyKeyboardMarkup(
        row_width=2,
        resize_keyboard=True
    )

    kb.add(
        types.KeyboardButton(
            "📈 STATISTICS"
        ),
        types.KeyboardButton(
            "🔑 KEY INFO"
        ),
        types.KeyboardButton(
            "📜 HISTORY"
        ),
        types.KeyboardButton(
            "⬅ MAIN MENU"
        ),
    )

    return kb


def admin_keyboard():

    kb = types.ReplyKeyboardMarkup(
        row_width=2,
        resize_keyboard=True
    )

    kb.add(
        types.KeyboardButton(
            "📦 ADD STOCK"
        ),
        types.KeyboardButton(
            "📊 STOCK STATUS"
        ),
        types.KeyboardButton(
            "🔑 CREATE KEY"
        ),
        types.KeyboardButton(
            "🚫 REVOKE KEY"
        ),
        types.KeyboardButton(
            "📢 BROADCAST"
        ),
        types.KeyboardButton(
            "👥 USER STATS"
        ),
        types.KeyboardButton(
            "⬅ MAIN MENU"
        ),
    )

    return kb


# ============================================================
# START
# ============================================================


@bot.message_handler(
    commands=["start", "help"]
)
def start(message):

    uid = message.from_user.id

    if not flood_ok(uid):
        bot.reply_to(
            message,
            "⏳ Please wait a moment."
            + credit_footer()
        )
        return

    user = ensure_user(
        uid,
        message.from_user.username
    )

    premium = has_premium(uid)

    status = (
        f"✨ PREMIUM · {premium_left(uid)}"
        if premium
        else "🔒 NO ACCESS"
    )

    text = (
        "╭━━━━━━━━━━━━━━━━━━╮\n"
        "     ✨ <b>ZYPHRAGEN</b> ✨\n"
        "╰━━━━━━━━━━━━━━━━━━╯\n\n"

        f"👋 Welcome, "
        f"<b>{message.from_user.first_name or 'User'}</b>!\n\n"

        "┌─ <b>ACCOUNT</b>\n"
        f"├ ID: <code>{uid}</code>\n"
        f"├ ROLE: <b>{user.get('role', 'USER')}</b>\n"
        f"└ STATUS: {status}\n"
        "└─────────────────\n\n"

        "🚀 <b>Premium Generator & Tools</b>\n"
        "🔑 Key-based access\n"
        "📊 Database generation\n"
        "🧰 File utilities\n"
        "👑 Admin management\n\n"

        f"👑 Owner: <b>{OWNER_USERNAME}</b>"
        + credit_footer()
    )

    bot.send_message(
        message.chat.id,
        text,
        reply_markup=main_keyboard(uid)
    )


@bot.message_handler(
    func=lambda m:
    m.text == "⬅ MAIN MENU"
)
def main_menu(message):
    start(message)


# ============================================================
# HELP
# ============================================================


@bot.message_handler(
    func=lambda m:
    m.text == "ℹ️ HELP & GUIDE"
)
def help_menu(message):

    uid = message.from_user.id

    text = (
        "╭━━━━━━━━━━━━━━━━━━╮\n"
        "      ℹ️ <b>HELP</b>\n"
        "╰━━━━━━━━━━━━━━━━━━╯\n\n"

        "🔑 <b>Redeem Key</b>\n"
        "Unlock premium access.\n\n"

        "📊 <b>Generate Database</b>\n"
        "Generate files from available stock.\n\n"

        "🛠 <b>Tools</b>\n"
        "File processing and utility tools.\n\n"

        "👤 <b>My Account</b>\n"
        "View your access and statistics.\n\n"

        f"👑 Owner: {OWNER_USERNAME}"
        + credit_footer()
    )

    bot.send_message(
        message.chat.id,
        text,
        reply_markup=main_keyboard(uid)
    )


# ============================================================
# ACCOUNT
# ============================================================


@bot.message_handler(
    func=lambda m:
    m.text == "👤 MY ACCOUNT"
)
def account(message):

    uid = message.from_user.id
    user = ensure_user(uid)

    text = (
        "╭━━━━━━━━━━━━━━━━━━╮\n"
        "      👤 <b>MY ACCOUNT</b>\n"
        "╰━━━━━━━━━━━━━━━━━━╯\n\n"

        f"🆔 ID: <code>{uid}</code>\n"
        f"👤 Role: <b>{user.get('role')}</b>\n"
        f"🔐 Access: <b>{premium_left(uid)}</b>\n"
        f"📊 Generations: <b>{user.get('generations', 0)}</b>\n"
        f"🕐 Last active: <code>{user.get('last_active', 'N/A')}</code>"
        + credit_footer()
    )

    bot.send_message(
        message.chat.id,
        text,
        reply_markup=account_keyboard()
    )


@bot.message_handler(
    func=lambda m:
    m.text == "📈 STATISTICS"
)
def statistics(message):

    uid = message.from_user.id
    user = ensure_user(uid)

    text = (
        "📈 <b>STATISTICS</b>\n\n"
        f"Generations: {user.get('generations', 0)}\n"
        f"Access left: {premium_left(uid)}\n"
        f"Last generation: "
        f"{user.get('last_gen') or 'NONE'}"
        + credit_footer()
    )

    bot.send_message(
        message.chat.id,
        text,
        reply_markup=account_keyboard()
    )


@bot.message_handler(
    func=lambda m:
    m.text == "🔑 KEY INFO"
)
def key_info(message):

    uid = message.from_user.id
    user = ensure_user(uid)

    text = (
        "🔑 <b>KEY INFO</b>\n\n"
        f"Current key: "
        f"<code>{user.get('access_key') or 'NONE'}</code>\n"
        f"Expires: <b>{premium_left(uid)}</b>"
        + credit_footer()
    )

    bot.send_message(
        message.chat.id,
        text,
        reply_markup=account_keyboard()
    )


@bot.message_handler(
    func=lambda m:
    m.text == "📜 HISTORY"
)
def history(message):

    uid = message.from_user.id
    user = ensure_user(uid)

    history_items = user.get(
        "history",
        []
    )[-10:]

    if history_items:
        content = "\n".join(
            f"• {item}"
            for item in history_items
        )
    else:
        content = "No history yet."

    bot.send_message(
        message.chat.id,
        "📜 <b>HISTORY</b>\n\n"
        + content
        + credit_footer(),
        reply_markup=account_keyboard()
    )


# ============================================================
# REDEEM
# ============================================================


@bot.message_handler(
    func=lambda m:
    m.text == "🔑 REDEEM KEY"
)
def redeem_start(message):

    uid = message.from_user.id

    user_state[uid] = {
        "action": "redeem"
    }

    bot.send_message(
        message.chat.id,
        "🔑 <b>REDEEM KEY</b>\n\n"
        "Send your key.\n\n"
        "Example:\n"
        "<code>ZYG-XXXX-XXXX-XXXX</code>"
        + credit_footer()
    )


def redeem_key(
    message,
    key
):

    uid = message.from_user.id

    key = key.strip().upper()

    keys = get_keys()

    if key not in keys:

        bot.send_message(
            message.chat.id,
            "❌ Invalid key."
            + credit_footer(),
            reply_markup=main_keyboard(uid)
        )
        return

    info = keys[key]

    if not info.get("active"):

        bot.send_message(
            message.chat.id,
            "❌ This key is inactive or already used."
            + credit_footer(),
            reply_markup=main_keyboard(uid)
        )
        return

    ensure_user(
        uid,
        message.from_user.username
    )

    users = get_users()
    suid = str(uid)

    hours = int(
        info.get(
            "hours",
            DEFAULT_KEY_HOURS
        )
    )

    current = max(
        users[suid].get(
            "access_until",
            0
        ),
        time.time()
    )

    users[suid]["access_until"] = (
        current
        + hours * 3600
    )

    users[suid]["access_key"] = key
    users[suid]["role"] = "PREMIUM"

    save_users(users)

    keys[key]["active"] = False
    keys[key]["used_by"] = uid
    keys[key]["used_at"] = datetime.now().isoformat()

    save_keys(keys)

    bot.send_message(
        message.chat.id,
        "✅ <b>KEY REDEEMED</b>\n\n"
        f"Access granted: <b>{hours} hour(s)</b>\n"
        f"Remaining: <b>{premium_left(uid)}</b>"
        + credit_footer(),
        reply_markup=main_keyboard(uid)
    )


# ============================================================
# GENERATE DATABASE
# ============================================================


@bot.message_handler(
    func=lambda m:
    m.text == "📊 GENERATE DATABASE"
)
def generate_start(message):

    uid = message.from_user.id

    if not has_premium(uid):

        bot.send_message(
            message.chat.id,
            "🔒 Premium access required."
            + credit_footer(),
            reply_markup=main_keyboard(uid)
        )
        return

    cooldowns = get_cooldowns()

    last = cooldowns.get(
        str(uid),
        0
    )

    remaining = int(
        last
        + GEN_COOLDOWN
        - time.time()
    )

    if remaining > 0:

        bot.send_message(
            message.chat.id,
            "⏳ <b>GENERATION COOLDOWN</b>\n\n"
            f"Please wait "
            f"{remaining // 60}m "
            f"{remaining % 60}s."
            + credit_footer(),
            reply_markup=main_keyboard(uid)
        )
        return

    user_state[uid] = {
        "action": "gen_cat"
    }

    bot.send_message(
        message.chat.id,
        "📊 <b>GENERATE DATABASE</b>\n\n"
        f"Choose a category.\n"
        f"Limit: {LINES_PER_GEN:,} lines."
        + credit_footer(),
        reply_markup=category_keyboard()
    )


def generate_database(
    message,
    category
):

    uid = message.from_user.id

    if category not in CATEGORIES:
        return

    lines = read_stock_lines(
        category,
        LINES_PER_GEN
    )

    if not lines:

        bot.send_message(
            message.chat.id,
            f"❌ No stock available for "
            f"<b>{CATEGORIES[category]['name']}</b>."
            + credit_footer(),
            reply_markup=main_keyboard(uid)
        )
        return

    cooldowns = get_cooldowns()

    cooldowns[str(uid)] = time.time()

    save_cooldowns(cooldowns)

    users = get_users()
    suid = str(uid)

    users[suid]["generations"] = (
        users[suid].get(
            "generations",
            0
        ) + 1
    )

    users[suid]["last_gen"] = (
        datetime.now().isoformat()
    )

    users[suid].setdefault(
        "history",
        []
    ).append(
        f"GEN "
        f"{CATEGORIES[category]['name']} "
        f"x{len(lines)}"
    )

    save_users(users)

    filename = (
        f"{category}_"
        f"{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
    )

    path = RESULTS_DIR / filename

    with open(
        path,
        "w",
        encoding="utf-8"
    ) as file:

        file.write(
            "\n".join(lines)
            + "\n"
        )

    with open(
        path,
        "rb"
    ) as file:

        bot.send_document(
            message.chat.id,
            file,
            caption=(
                f"✅ <b>{len(lines):,} lines generated</b>\n"
                f"Category: {CATEGORIES[category]['name']}\n"
                f"Remaining stock: "
                f"{stock_count(category)}"
                + credit_footer()
            ),
            reply_markup=main_keyboard(uid)
        )

    try:
        path.unlink()
    except Exception:
        pass


# ============================================================
# TOOLS
# ============================================================


@bot.message_handler(
    func=lambda m:
    m.text == "🛠 TOOLS"
)
def tools_menu(message):

    uid = message.from_user.id

    if not has_premium(uid):

        bot.send_message(
            message.chat.id,
            "🔒 Premium access required."
            + credit_footer(),
            reply_markup=main_keyboard(uid)
        )
        return

    text = (
        "╭━━━━━━━━━━━━━━━━━━╮\n"
        "       🛠 <b>TOOLS</b>\n"
        "╰━━━━━━━━━━━━━━━━━━╯\n\n"

        "🔗 URL REMOVER\n"
        "🧹 DUP CLEANER\n"
        "🔐 PY ENCRYPTOR\n"
        "📎 MERGE FILES\n"
        "✂ SPLIT FILE\n"
        "📥 DOWNLOAD TOOL\n"
        "📡 MONITOR\n\n"

        f"👑 {OWNER_USERNAME}"
        + credit_footer()
    )

    bot.send_message(
        message.chat.id,
        text,
        reply_markup=tools_keyboard()
    )


# ============================================================
# URL REMOVER
# ============================================================


@bot.message_handler(
    func=lambda m:
    m.text == "🔗 URL REMOVER"
)
def url_remove_start(message):

    user_state[
        message.from_user.id
    ] = {
        "action": "url_remove"
    }

    bot.send_message(
        message.chat.id,
        "🔗 <b>URL REMOVER</b>\n\n"
        "Upload a TXT file and URLs will be removed."
        + credit_footer()
    )


# ============================================================
# DUP CLEANER
# ============================================================


@bot.message_handler(
    func=lambda m:
    m.text == "🧹 DUP CLEANER"
)
def duplicate_start(message):

    user_state[
        message.from_user.id
    ] = {
        "action": "dup_clean"
    }

    bot.send_message(
        message.chat.id,
        "🧹 <b>DUP CLEANER</b>\n\n"
        "Upload a TXT file."
        + credit_footer()
    )


# ============================================================
# PY ENCRYPTOR
# ============================================================


@bot.message_handler(
    func=lambda m:
    m.text == "🔐 PY ENCRYPTOR"
)
def encrypt_start(message):

    user_state[
        message.from_user.id
    ] = {
        "action": "encrypt"
    }

    bot.send_message(
        message.chat.id,
        "🔐 <b>PY ENCRYPTOR</b>\n\n"
        "Upload a Python file.\n"
        "The file will be encoded using Base64."
        + credit_footer()
    )


def encrypt_python(source):

    encoded = base64.b64encode(
        source.encode()
    ).decode()

    return (
        "# ZyphraGen Python Encoder\n"
        "# Created by @nelzryzz\n\n"
        "import base64\n\n"
        f"exec(base64.b64decode("
        f"'{encoded}'"
        f").decode())\n"
    )


# ============================================================
# MERGE / SPLIT
# ============================================================


@bot.message_handler(
    func=lambda m:
    m.text == "📎 MERGE FILES"
)
def merge_start(message):

    user_state[
        message.from_user.id
    ] = {
        "action": "merge",
        "files": []
    }

    bot.send_message(
        message.chat.id,
        "📎 <b>MERGE FILES</b>\n\n"
        "Upload multiple TXT files.\n"
        "Send /done when finished."
        + credit_footer()
    )


@bot.message_handler(
    func=lambda m:
    m.text == "✂ SPLIT FILE"
)
def split_start(message):

    user_state[
        message.from_user.id
    ] = {
        "action": "split"
    }

    bot.send_message(
        message.chat.id,
        "✂ <b>SPLIT FILE</b>\n\n"
        "Upload a TXT file."
        + credit_footer()
    )


# ============================================================
# DOWNLOAD
# ============================================================


@bot.message_handler(
    func=lambda m:
    m.text == "📥 DOWNLOAD TOOL"
)
def download_start(message):

    user_state[
        message.from_user.id
    ] = {
        "action": "download"
    }

    bot.send_message(
        message.chat.id,
        "📥 <b>DOWNLOAD TOOL</b>\n\n"
        "Send an HTTP/HTTPS file URL.\n"
        f"Maximum: {MAX_DOWNLOAD_MB} MB."
        + credit_footer()
    )


# ============================================================
# MONITOR
# ============================================================


@bot.message_handler(
    func=lambda m:
    m.text == "📡 MONITOR"
)
def monitor(message):

    if not active_jobs:

        bot.send_message(
            message.chat.id,
            "📡 No active jobs."
            + credit_footer(),
            reply_markup=tools_keyboard()
        )

        return

    rows = []

    for job_id, job in active_jobs.items():

        rows.append(
            f"• <code>{job_id}</code> "
            f"· {job.get('status')}"
        )

    bot.send_message(
        message.chat.id,
        "📡 <b>ACTIVE JOBS</b>\n\n"
        + "\n".join(rows)
        + credit_footer(),
        reply_markup=tools_keyboard()
    )


# ============================================================
# DISABLED DANGEROUS TOOLS
# ============================================================


@bot.message_handler(
    func=lambda m:
    m.text == "💣 SMS BOMBER"
)
def bomber_disabled(message):

    bot.send_message(
        message.chat.id,
        "💣 <b>SMS BOMBER</b>\n\n"
        "This feature is disabled in the public build."
        + credit_footer()
    )


@bot.message_handler(
    func=lambda m:
    m.text == "🛡 CHECKER"
)
def checker_disabled(message):

    bot.send_message(
        message.chat.id,
        "🛡 <b>CHECKER</b>\n\n"
        "Credential/login checking is disabled "
        "in this build."
        + credit_footer()
    )


# ============================================================
# ADMIN
# ============================================================


@bot.message_handler(
    func=lambda m:
    m.text == "👑 ADMIN PANEL"
)
def admin_panel(message):

    uid = message.from_user.id

    if not is_admin(uid):
        return

    bot.send_message(
        message.chat.id,
        "╭━━━━━━━━━━━━━━━━━━╮\n"
        "      👑 <b>ADMIN PANEL</b>\n"
        "╰━━━━━━━━━━━━━━━━━━╯\n\n"
        "Manage stock, keys and users."
        + credit_footer(),
        reply_markup=admin_keyboard()
    )


@bot.message_handler(
    func=lambda m:
    m.text == "📊 STOCK STATUS"
)
def stock_status(message):

    uid = message.from_user.id

    if not is_admin(uid):
        return

    rows = []
    total = 0

    for key, category in CATEGORIES.items():

        count = stock_count(key)
        total += count

        rows.append(
            f"• {category['name']}: "
            f"<b>{count:,}</b>"
        )

    text = (
        "📊 <b>STOCK STATUS</b>\n\n"
        + "\n".join(rows)
        + f"\n\nTotal: <b>{total:,}</b>"
        + credit_footer()
    )

    bot.send_message(
        message.chat.id,
        text,
        reply_markup=admin_keyboard()
    )


@bot.message_handler(
    func=lambda m:
    m.text == "📦 ADD STOCK"
)
def add_stock_start(message):

    uid = message.from_user.id

    if not is_admin(uid):
        return

    user_state[uid] = {
        "action": "admin_stock_cat"
    }

    bot.send_message(
        message.chat.id,
        "📦 <b>ADD STOCK</b>\n\n"
        "Select a category."
        + credit_footer(),
        reply_markup=category_keyboard()
    )


@bot.message_handler(
    func=lambda m:
    m.text == "🔑 CREATE KEY"
)
def create_key_start(message):

    uid = message.from_user.id

    if not is_admin(uid):
        return

    user_state[uid] = {
        "action": "create_key"
    }

    bot.send_message(
        message.chat.id,
        "🔑 Send the number of hours.\n\n"
        "Example: <code>24</code>"
        + credit_footer()
    )


@bot.message_handler(
    func=lambda m:
    m.text == "🚫 REVOKE KEY"
)
def revoke_key_start(message):

    uid = message.from_user.id

    if not is_admin(uid):
        return

    user_state[uid] = {
        "action": "revoke_key"
    }

    bot.send_message(
        message.chat.id,
        "🚫 Send the key to revoke."
        + credit_footer()
    )


@bot.message_handler(
    func=lambda m:
    m.text == "👥 USER STATS"
)
def user_stats(message):

    uid = message.from_user.id

    if not is_admin(uid):
        return

    users = get_users()

    active = sum(
        1
        for user in users.values()
        if user.get(
            "access_until",
            0
        ) > time.time()
    )

    generations = sum(
        user.get(
            "generations",
            0
        )
        for user in users.values()
    )

    text = (
        "👥 <b>USER STATISTICS</b>\n\n"
        f"Total users: <b>{len(users)}</b>\n"
        f"Active premium: <b>{active}</b>\n"
        f"Generations: <b>{generations}</b>"
        + credit_footer()
    )

    bot.send_message(
        message.chat.id,
        text,
        reply_markup=admin_keyboard()
    )


@bot.message_handler(
    func=lambda m:
    m.text == "📢 BROADCAST"
)
def broadcast_start(message):

    uid = message.from_user.id

    if not is_admin(uid):
        return

    user_state[uid] = {
        "action": "broadcast"
    }

    bot.send_message(
        message.chat.id,
        "📢 Send the broadcast message."
        + credit_footer()
    )


# ============================================================
# CANCEL
# ============================================================


@bot.message_handler(
    func=lambda m:
    m.text in (
        "❌ CANCEL",
        "⬅ CANCEL"
    )
)
def cancel(message):

    uid = message.from_user.id

    user_state.pop(
        uid,
        None
    )

    bot.send_message(
        message.chat.id,
        "❌ Cancelled."
        + credit_footer(),
        reply_markup=main_keyboard(uid)
    )


# ============================================================
# DOCUMENT HANDLER
# ============================================================


@bot.message_handler(
    content_types=["document"]
)
def document_handler(message):

    uid = message.from_user.id

    state = user_state.get(
        uid,
        {}
    )

    action = state.get(
        "action"
    )

    if not action:
        return

    try:

        file_info = bot.get_file(
            message.document.file_id
        )

        downloaded = bot.download_file(
            file_info.file_path
        )

        raw = downloaded.decode(
            "utf-8",
            errors="ignore"
        )

        lines = [
            line.strip()
            for line in raw.splitlines()
            if line.strip()
        ]

    except Exception as exc:

        bot.send_message(
            message.chat.id,
            f"❌ File error: {exc}"
            + credit_footer()
        )

        return

    # --------------------------------------------------------
    # ADMIN STOCK
    # --------------------------------------------------------

    if action == "admin_stock_file":

        category = state.get(
            "category"
        )

        if not category:
            return

        added, skipped = add_stock_lines(
            category,
            lines
        )

        user_state.pop(
            uid,
            None
        )

        bot.send_message(
            message.chat.id,
            "✅ <b>STOCK UPDATED</b>\n\n"
            f"Category: {CATEGORIES[category]['name']}\n"
            f"Added: {added:,}\n"
            f"Duplicates: {skipped:,}\n"
            f"Total: {stock_count(category):,}"
            + credit_footer(),
            reply_markup=admin_keyboard()
        )

        return

    # --------------------------------------------------------
    # URL REMOVE
    # --------------------------------------------------------

    if action == "url_remove":

        url_pattern = re.compile(
            r"https?://\S+|www\.\S+",
            re.IGNORECASE
        )

        cleaned = [
            url_pattern.sub(
                "",
                line
            ).strip()
            for line in lines
        ]

        filename = (
            f"cleaned_"
            f"{int(time.time())}.txt"
        )

        path = RESULTS_DIR / filename

        with open(
            path,
            "w",
            encoding="utf-8"
        ) as file:

            file.write(
                "\n".join(cleaned)
                + "\n"
            )

        with open(
            path,
            "rb"
        ) as file:

            bot.send_document(
                message.chat.id,
                file,
                caption=(
                    "✅ <b>URLs removed</b>\n"
                    f"Lines: {len(cleaned)}"
                    + credit_footer()
                ),
                reply_markup=tools_keyboard()
            )

        path.unlink(
            missing_ok=True
        )

        user_state.pop(
            uid,
            None
        )

        return

    # --------------------------------------------------------
    # DUP CLEAN
    # --------------------------------------------------------

    if action == "dup_clean":

        seen = set()
        unique = []

        for line in lines:

            if line not in seen:

                seen.add(line)
                unique.append(line)

        filename = (
            f"unique_"
            f"{int(time.time())}.txt"
        )

        path = RESULTS_DIR / filename

        with open(
            path,
            "w",
            encoding="utf-8"
        ) as file:

            file.write(
                "\n".join(unique)
                + "\n"
            )

        with open(
            path,
            "rb"
        ) as file:

            bot.send_document(
                message.chat.id,
                file,
                caption=(
                    "✅ <b>DUP CLEANER</b>\n"
                    f"Original: {len(lines):,}\n"
                    f"Unique: {len(unique):,}"
                    + credit_footer()
                ),
                reply_markup=tools_keyboard()
            )

        path.unlink(
            missing_ok=True
        )

        user_state.pop(
            uid,
            None
        )

        return

    # --------------------------------------------------------
    # PY ENCRYPT
    # --------------------------------------------------------

    if action == "encrypt":

        encrypted = encrypt_python(
            raw
        )

        filename = (
            f"encrypted_"
            f"{int(time.time())}.py"
        )

        path = RESULTS_DIR / filename

        with open(
            path,
            "w",
            encoding="utf-8"
        ) as file:

            file.write(encrypted)

        with open(
            path,
            "rb"
        ) as file:

            bot.send_document(
                message.chat.id,
                file,
                caption=(
                    "✅ Python file encoded."
                    + credit_footer()
                ),
                reply_markup=tools_keyboard()
            )

        path.unlink(
            missing_ok=True
        )

        user_state.pop(
            uid,
            None
        )

        return

    # --------------------------------------------------------
    # MERGE
    # --------------------------------------------------------

    if action == "merge":

        state.setdefault(
            "files",
            []
        )

        state["files"].append(
            lines
        )

        bot.send_message(
            message.chat.id,
            f"📎 File added.\n"
            f"Files: {len(state['files'])}\n\n"
            "Send another file or <code>/done</code>."
            + credit_footer()
        )

        return

    # --------------------------------------------------------
    # SPLIT
    # --------------------------------------------------------

    if action == "split":

        user_state[uid] = {
            "action": "split_lines",
            "lines": lines
        }

        bot.send_message(
            message.chat.id,
            f"📦 Received {len(lines):,} lines.\n\n"
            "Send lines per file.\n"
            "Example: <code>100</code>"
            + credit_footer()
        )

        return


# ============================================================
# TEXT ROUTER
# ============================================================


@bot.message_handler(
    func=lambda m: True,
    content_types=["text"]
)
def text_router(message):

    uid = message.from_user.id
    text = (
        message.text or ""
    ).strip()

    state = user_state.get(
        uid,
        {}
    )

    action = state.get(
        "action"
    )

    # --------------------------------------------------------
    # REDEEM
    # --------------------------------------------------------

    if action == "redeem":

        redeem_key(
            message,
            text
        )

        user_state.pop(
            uid,
            None
        )

        return

    # --------------------------------------------------------
    # GENERATE CATEGORY
    # --------------------------------------------------------

    if action == "gen_cat":

        mapping = {
            category["name"]: key
            for key, category
            in CATEGORIES.items()
        }

        if text in mapping:

            generate_database(
                message,
                mapping[text]
            )

            user_state.pop(
                uid,
                None
            )

        return

    # --------------------------------------------------------
    # ADMIN STOCK CATEGORY
    # --------------------------------------------------------

    if action == "admin_stock_cat":

        mapping = {
            category["name"]: key
            for key, category
            in CATEGORIES.items()
        }

        if text in mapping:

            user_state[uid] = {
                "action": "admin_stock_file",
                "category": mapping[text]
            }

            bot.send_message(
                message.chat.id,
                f"📦 Category selected:\n"
                f"<b>{text}</b>\n\n"
                "Now upload the TXT file."
                + credit_footer()
            )

        return

    # --------------------------------------------------------
    # CREATE KEY
    # --------------------------------------------------------

    if action == "create_key":

        try:

            hours = int(text)

            if hours <= 0:
                raise ValueError

            key = generate_key(
                hours
            )

            bot.send_message(
                message.chat.id,
                "✅ <b>KEY CREATED</b>\n\n"
                f"Duration: {hours}h\n"
                f"Key:\n"
                f"<code>{key}</code>"
                + credit_footer(),
                reply_markup=admin_keyboard()
            )

        except ValueError:

            bot.send_message(
                message.chat.id,
                "❌ Send a valid positive number."
                + credit_footer()
            )

        user_state.pop(
            uid,
            None
        )

        return

    # --------------------------------------------------------
    # REVOKE KEY
    # --------------------------------------------------------

    if action == "revoke_key":

        keys = get_keys()
        key = text.upper()

        if key in keys:

            keys[key]["active"] = False

            save_keys(keys)

            response = (
                f"🚫 Key <code>{key}</code> revoked."
            )

        else:

            response = "❌ Key not found."

        bot.send_message(
            message.chat.id,
            response + credit_footer(),
            reply_markup=admin_keyboard()
        )

        user_state.pop(
            uid,
            None
        )

        return

    # --------------------------------------------------------
    # BROADCAST
    # --------------------------------------------------------

    if action == "broadcast":

        if len(text) > MAX_BROADCAST:

            bot.send_message(
                message.chat.id,
                "❌ Message is too long."
                + credit_footer()
            )

            return

        users = get_users()
        sent = 0

        for user_id in users:

            try:

                bot.send_message(
                    int(user_id),
                    "📢 <b>ANNOUNCEMENT</b>\n\n"
                    + text
                    + credit_footer()
                )

                sent += 1

            except Exception:
                pass

        bot.send_message(
            message.chat.id,
            f"✅ Broadcast sent to {sent} users."
            + credit_footer(),
            reply_markup=admin_keyboard()
        )

        user_state.pop(
            uid,
            None
        )

        return

    # --------------------------------------------------------
    # DOWNLOAD
    # --------------------------------------------------------

    if action == "download":

        if not re.match(
            r"^https?://",
            text,
            re.IGNORECASE
        ):

            bot.send_message(
                message.chat.id,
                "❌ Invalid URL."
                + credit_footer()
            )

            return

        try:

            response = requests.get(
                text,
                timeout=30,
                stream=True
            )

            response.raise_for_status()

            content_length = int(
                response.headers.get(
                    "content-length",
                    0
                )
            )

            if content_length > (
                MAX_DOWNLOAD_MB
                * 1024
                * 1024
            ):

                bot.send_message(
                    message.chat.id,
                    "❌ File is too large."
                    + credit_footer()
                )

                return

            filename = (
                text.rstrip("/")
                .split("/")[-1]
                or "download.bin"
            )

            filename = re.sub(
                r"[^A-Za-z0-9._-]",
                "_",
                filename
            )

            path = RESULTS_DIR / filename

            total = 0

            with open(
                path,
                "wb"
            ) as file:

                for chunk in response.iter_content(
                    chunk_size=8192
                ):

                    if not chunk:
                        continue

                    total += len(chunk)

                    if total > (
                        MAX_DOWNLOAD_MB
                        * 1024
                        * 1024
                    ):

                        raise ValueError(
                            "File exceeds size limit."
                        )

                    file.write(chunk)

            with open(
                path,
                "rb"
            ) as file:

                bot.send_document(
                    message.chat.id,
                    file,
                    caption=(
                        "✅ Download complete."
                        + credit_footer()
                    ),
                    reply_markup=tools_keyboard()
                )

            path.unlink(
                missing_ok=True
            )

        except Exception as exc:

            bot.send_message(
                message.chat.id,
                f"❌ Download failed: {exc}"
                + credit_footer()
            )

        user_state.pop(
            uid,
            None
        )

        return

    # --------------------------------------------------------
    # SPLIT
    # --------------------------------------------------------

    if action == "split_lines":

        try:

            per_file = int(text)

            if per_file <= 0:
                raise ValueError

            lines = state.get(
                "lines",
                []
            )

            parts = [
                lines[index:index + per_file]
                for index in range(
                    0,
                    len(lines),
                    per_file
                )
            ]

            for index, part in enumerate(
                parts,
                1
            ):

                filename = (
                    f"part_{index}.txt"
                )

                path = RESULTS_DIR / filename

                with open(
                    path,
                    "w",
                    encoding="utf-8"
                ) as file:

                    file.write(
                        "\n".join(part)
                        + "\n"
                    )

                with open(
                    path,
                    "rb"
                ) as file:

                    bot.send_document(
                        message.chat.id,
                        file,
                        caption=(
                            f"📦 Part {index}/"
                            f"{len(parts)}"
                            + credit_footer()
                        )
                    )

                path.unlink(
                    missing_ok=True
                )

            bot.send_message(
                message.chat.id,
                f"✅ Split into {len(parts)} files."
                + credit_footer(),
                reply_markup=tools_keyboard()
            )

        except ValueError:

            bot.send_message(
                message.chat.id,
                "❌ Send a valid number."
                + credit_footer()
            )

        user_state.pop(
            uid,
            None
        )

        return

    # --------------------------------------------------------
    # MERGE DONE
    # --------------------------------------------------------

    if action == "merge" and text == "/done":

        files = state.get(
            "files",
            []
        )

        merged = []

        for file_lines in files:
            merged.extend(
                file_lines
            )

        filename = (
            f"merged_"
            f"{int(time.time())}.txt"
        )

        path = RESULTS_DIR / filename

        with open(
            path,
            "w",
            encoding="utf-8"
        ) as file:

            file.write(
                "\n".join(merged)
                + "\n"
            )

        with open(
            path,
            "rb"
        ) as file:

            bot.send_document(
                message.chat.id,
                file,
                caption=(
                    f"✅ Merged {len(files)} files\n"
                    f"Total lines: {len(merged):,}"
                    + credit_footer()
                ),
                reply_markup=tools_keyboard()
            )

        path.unlink(
            missing_ok=True
        )

        user_state.pop(
            uid,
            None
        )

        return


# ============================================================
# ERROR HANDLER
# ============================================================


@bot.message_handler(
    commands=["status"]
)
def bot_status(message):

    bot.send_message(
        message.chat.id,
        "🟢 <b>ZYPHRAGEN ONLINE</b>\n\n"
        f"Owner: {OWNER_USERNAME}\n"
        f"Time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
        + credit_footer()
    )


# ============================================================
# START
# ============================================================


def run_bot():

    print("=" * 60)
    print(" ZYPHRAGEN")
    print(" Premium Generator & Tools")
    print(" Owner: @nelzryzz")
    print("=" * 60)

    bot.infinity_polling(
        timeout=60,
        long_polling_timeout=60,
        skip_pending=True
    )


if __name__ == "__main__":

    # Render's Web Service requires an HTTP server.
    # Gunicorn normally starts Flask.
    #
    # The bot itself is started in a background thread
    # when this module is imported.

    threading.Thread(
        target=run_bot,
        daemon=True
    ).start()

    port = int(
        os.getenv(
            "PORT",
            "10000"
        )
    )

    app.run(
        host="0.0.0.0",
        port=port,
        threaded=True
    )
