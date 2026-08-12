#!/usr/bin/env python3
"""
NELZRYZZ GEN
Premium Generator & Utility Bot

Created by @nelzryzz
Owner: @nelzryzz
"""

import os
import re
import time
import json
import base64
import random
import string
import threading
import tempfile
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Tuple

import telebot
from telebot import types
import requests


# ═══════════════════════════════════════════════════════════════
# CONFIG
# ═══════════════════════════════════════════════════════════════

BOT_TOKEN = os.getenv("BOT_TOKEN")

ADMIN_IDS = [
    7842341917,
]

OWNER_USERNAME = "@nelzryzz"
BOT_NAME = "NELZRYZZ GEN"
BOT_TAGLINE = "Premium Generator & Utility Bot"
CREDIT_TEXT = "Created by @nelzryzz"

KEY_PREFIX = "NELZ"
DEFAULT_KEY_HOURS = 1

FLOOD_COOLDOWN = 1.2
MAX_BROADCAST = 600
MAX_DOWNLOAD_MB = 50

LINES_PER_GEN = 1000
GEN_COOLDOWN = 600


# ═══════════════════════════════════════════════════════════════
# PATHS
# ═══════════════════════════════════════════════════════════════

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


# ═══════════════════════════════════════════════════════════════
# CATEGORIES
# ═══════════════════════════════════════════════════════════════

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
        "name": "GARENA A",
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


# ═══════════════════════════════════════════════════════════════
# BOT
# ═══════════════════════════════════════════════════════════════

if not BOT_TOKEN:
    raise RuntimeError(
        "BOT_TOKEN environment variable is missing.\n"
        "Set BOT_TOKEN before starting the bot."
    )

bot = telebot.TeleBot(
    BOT_TOKEN,
    parse_mode="HTML",
)

_lock = threading.Lock()

user_state: Dict[int, dict] = {}
flood_last: Dict[int, float] = {}
active_jobs: Dict[str, dict] = {}


# ═══════════════════════════════════════════════════════════════
# BRANDING
# ═══════════════════════════════════════════════════════════════

def credit_footer():
    return (
        "\n\n"
        "━━━━━━━━━━━━━━━━━━━━\n"
        f"✦ <b>{BOT_NAME}</b>\n"
        f"✦ {CREDIT_TEXT}\n"
        "━━━━━━━━━━━━━━━━━━━━"
    )


def header(title: str, emoji: str = "✦"):
    return (
        "╭━━━━━━━━━━━━━━━━━━━━╮\n"
        f"   {emoji} <b>{title}</b>\n"
        "╰━━━━━━━━━━━━━━━━━━━━╯"
    )


# ═══════════════════════════════════════════════════════════════
# JSON STORAGE
# ═══════════════════════════════════════════════════════════════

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
        temp_path = path.with_suffix(".tmp")

        with open(temp_path, "w", encoding="utf-8") as file:
            json.dump(
                data,
                file,
                indent=2,
                ensure_ascii=False,
            )

        os.replace(temp_path, path)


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


# ═══════════════════════════════════════════════════════════════
# USER SYSTEM
# ═══════════════════════════════════════════════════════════════

def is_admin(uid: int) -> bool:
    return uid in ADMIN_IDS


def flood_ok(uid: int) -> bool:
    now = time.time()

    previous = flood_last.get(uid, 0)

    if now - previous < FLOOD_COOLDOWN:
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

        if username and users[suid].get("username") != username:
            users[suid]["username"] = username
            changed = True

        users[suid]["last_active"] = datetime.now().isoformat()
        changed = True

        if changed:
            save_users(users)

    return users[suid]


def has_premium(uid: int) -> bool:
    if is_admin(uid):
        return True

    user = ensure_user(uid)

    return time.time() < user.get("access_until", 0)


def premium_left(uid: int) -> str:
    if is_admin(uid):
        return "∞"

    user = ensure_user(uid)

    seconds = int(
        user.get("access_until", 0) - time.time()
    )

    if seconds <= 0:
        return "0"

    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    days, hours = divmod(hours, 24)

    if days:
        return f"{days}d {hours}h"

    if hours:
        return f"{hours}h {minutes}m"

    return f"{minutes}m"


# ═══════════════════════════════════════════════════════════════
# STOCK
# ═══════════════════════════════════════════════════════════════

def stock_count(category: str) -> int:
    path = STOCK_DIR / CATEGORIES[category]["file"]

    if not path.exists():
        return 0

    with open(
        path,
        "r",
        encoding="utf-8",
        errors="ignore",
    ) as file:
        return sum(
            1
            for line in file
            if line.strip()
        )


def read_stock_lines(
    category: str,
    amount: int,
) -> List[str]:

    path = STOCK_DIR / CATEGORIES[category]["file"]

    if not path.exists():
        return []

    with _lock:
        with open(
            path,
            "r",
            encoding="utf-8",
            errors="ignore",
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
            encoding="utf-8",
        ) as file:
            if remaining:
                file.write(
                    "\n".join(remaining) + "\n"
                )

    return selected


def add_stock_lines(
    category: str,
    lines: List[str],
) -> Tuple[int, int]:

    path = STOCK_DIR / CATEGORIES[category]["file"]

    with _lock:

        existing = set()

        if path.exists():
            with open(
                path,
                "r",
                encoding="utf-8",
                errors="ignore",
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
                continue

            existing.add(line)
            new_lines.append(line)
            added += 1

        if new_lines:
            with open(
                path,
                "a",
                encoding="utf-8",
            ) as file:
                file.write(
                    "\n".join(new_lines) + "\n"
                )

    return added, skipped


# ═══════════════════════════════════════════════════════════════
# KEY SYSTEM
# ═══════════════════════════════════════════════════════════════

def generate_key(hours: int = DEFAULT_KEY_HOURS):

    def part():
        return "".join(
            random.choices(
                string.ascii_uppercase + string.digits,
                k=4,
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


# ═══════════════════════════════════════════════════════════════
# KEYBOARDS
# ═══════════════════════════════════════════════════════════════

def main_keyboard(uid: int):

    kb = types.ReplyKeyboardMarkup(
        row_width=2,
        resize_keyboard=True,
    )

    if has_premium(uid):

        kb.add(
            types.KeyboardButton(
                "📊 GENERATE DATABASE"
            ),
            types.KeyboardButton(
                "👤 MY ACCOUNT"
            ),
        )

        kb.add(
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
                "👤 MY ACCOUNT"
            ),
        )

        kb.add(
            types.KeyboardButton(
                "ℹ️ HELP & GUIDE"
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
        resize_keyboard=True,
    )

    kb.add(
        types.KeyboardButton("🔗 URL REMOVER"),
        types.KeyboardButton("🧹 DUP CLEANER"),
    )

    kb.add(
        types.KeyboardButton("🔐 PY ENCODER"),
        types.KeyboardButton("📎 MERGE FILES"),
    )

    kb.add(
        types.KeyboardButton("✂ SPLIT FILE"),
        types.KeyboardButton("📥 DOWNLOAD TOOL"),
    )

    kb.add(
        types.KeyboardButton("📡 MONITOR"),
        types.KeyboardButton("🌐 GLOBAL CHAT"),
    )

    kb.add(
        types.KeyboardButton("⬅ MAIN MENU")
    )

    return kb


def admin_keyboard():

    kb = types.ReplyKeyboardMarkup(
        row_width=2,
        resize_keyboard=True,
    )

    kb.add(
        types.KeyboardButton("📦 ADD STOCK"),
        types.KeyboardButton("📊 STOCK STATUS"),
    )

    kb.add(
        types.KeyboardButton("🔑 CREATE KEY"),
        types.KeyboardButton("🚫 REVOKE KEY"),
    )

    kb.add(
        types.KeyboardButton("📢 BROADCAST"),
        types.KeyboardButton("👥 USER STATS"),
    )

    kb.add(
        types.KeyboardButton("⬅ MAIN MENU")
    )

    return kb


def category_keyboard():

    kb = types.ReplyKeyboardMarkup(
        row_width=2,
        resize_keyboard=True,
    )

    buttons = [
        types.KeyboardButton(
            category["name"]
        )
        for category in CATEGORIES.values()
    ]

    for index in range(0, len(buttons), 2):
        kb.add(*buttons[index:index + 2])

    kb.add(
        types.KeyboardButton("❌ CANCEL")
    )

    return kb


def account_keyboard():

    kb = types.ReplyKeyboardMarkup(
        row_width=2,
        resize_keyboard=True,
    )

    kb.add(
        types.KeyboardButton("📈 STATISTICS"),
        types.KeyboardButton("🔑 KEY INFO"),
    )

    kb.add(
        types.KeyboardButton("📜 HISTORY"),
        types.KeyboardButton("💬 FEEDBACK"),
    )

    kb.add(
        types.KeyboardButton("⬅ MAIN MENU")
    )

    return kb


def cancel_keyboard():

    kb = types.ReplyKeyboardMarkup(
        resize_keyboard=True
    )

    kb.add(
        types.KeyboardButton("❌ CANCEL")
    )

    return kb


# ═══════════════════════════════════════════════════════════════
# START
# ═══════════════════════════════════════════════════════════════

@bot.message_handler(
    commands=["start", "help"]
)
def cmd_start(message):

    uid = message.from_user.id

    if not flood_ok(uid):

        bot.reply_to(
            message,
            "⏳ <b>PLEASE WAIT</b>\n\n"
            "You're sending commands too quickly."
            + credit_footer(),
        )

        return

    user = ensure_user(
        uid,
        message.from_user.username,
    )

    premium = has_premium(uid)

    if premium:
        status = (
            f"🟢 PREMIUM · "
            f"{premium_left(uid)}"
        )
    else:
        status = "🔴 LOCKED · REDEEM KEY"

    name = (
        message.from_user.first_name
        or "User"
    )

    text = (
        f"{header(BOT_NAME, '✦')}\n"
        f"<i>{BOT_TAGLINE}</i>\n\n"

        f"👋 <b>Welcome, {name}!</b>\n\n"

        "╭─ <b>ACCOUNT</b>\n"
        f"│ 👤 ID       <code>{uid}</code>\n"
        f"│ 🎭 ROLE     <b>{user.get('role', 'USER')}</b>\n"
        f"│ 🔐 STATUS   {status}\n"
        "╰────────────────────\n\n"

        "⚡ Fast\n"
        "🔐 Secure\n"
        "✨ Premium\n\n"

        f"👑 Owner: <b>{OWNER_USERNAME}</b>"
        + credit_footer()
    )

    bot.send_message(
        message.chat.id,
        text,
        reply_markup=main_keyboard(uid),
    )


# ═══════════════════════════════════════════════════════════════
# MAIN MENU
# ═══════════════════════════════════════════════════════════════

@bot.message_handler(
    func=lambda m: m.text == "⬅ MAIN MENU"
)
def back_main(message):

    user_state.pop(
        message.from_user.id,
        None,
    )

    cmd_start(message)


# ═══════════════════════════════════════════════════════════════
# HELP
# ═══════════════════════════════════════════════════════════════

@bot.message_handler(
    func=lambda m: m.text == "ℹ️ HELP & GUIDE"
)
def help_guide(message):

    uid = message.from_user.id

    text = (
        f"{header('HELP & GUIDE', 'ℹ️')}\n\n"

        "🔑 <b>REDEEM KEY</b>\n"
        "Unlock premium access.\n\n"

        "📊 <b>GENERATE DATABASE</b>\n"
        "Generate a text file from your available stock.\n\n"

        "🛠 <b>TOOLS</b>\n"
        "Use the available file and utility tools.\n\n"

        "👤 <b>MY ACCOUNT</b>\n"
        "View your account, access and history.\n\n"

        "👑 <b>ADMIN</b>\n"
        "Manage stock, keys and users.\n\n"

        f"Owner: <b>{OWNER_USERNAME}</b>"
        + credit_footer()
    )

    bot.send_message(
        message.chat.id,
        text,
        reply_markup=main_keyboard(uid),
    )


# ═══════════════════════════════════════════════════════════════
# ACCOUNT
# ═══════════════════════════════════════════════════════════════

@bot.message_handler(
    func=lambda m: m.text == "👤 MY ACCOUNT"
)
def my_account(message):

    uid = message.from_user.id

    user = ensure_user(
        uid,
        message.from_user.username,
    )

    status = (
        "🟢 PREMIUM"
        if has_premium(uid)
        else "🔴 NO ACCESS"
    )

    text = (
        f"{header('MY ACCOUNT', '👤')}\n\n"

        f"🆔 ID\n"
        f"<code>{uid}</code>\n\n"

        f"🎭 ROLE\n"
        f"<b>{user.get('role', 'USER')}</b>\n\n"

        f"🔐 STATUS\n"
        f"{status}\n\n"

        f"⏱ ACCESS\n"
        f"<b>{premium_left(uid)}</b>\n\n"

        f"📊 GENERATIONS\n"
        f"<b>{user.get('generations', 0)}</b>\n\n"

        f"👑 OWNER\n"
        f"<b>{OWNER_USERNAME}</b>"
        + credit_footer()
    )

    bot.send_message(
        message.chat.id,
        text,
        reply_markup=account_keyboard(),
    )


@bot.message_handler(
    func=lambda m: m.text == "📈 STATISTICS"
)
def statistics(message):

    uid = message.from_user.id
    user = ensure_user(uid)

    text = (
        f"{header('STATISTICS', '📈')}\n\n"
        f"📊 Generations: "
        f"<b>{user.get('generations', 0)}</b>\n"
        f"⏱ Access: "
        f"<b>{premium_left(uid)}</b>\n"
        f"🔑 Key: "
        f"<code>{user.get('access_key') or 'NONE'}</code>"
        + credit_footer()
    )

    bot.send_message(
        message.chat.id,
        text,
        reply_markup=account_keyboard(),
    )


@bot.message_handler(
    func=lambda m: m.text == "🔑 KEY INFO"
)
def key_info(message):

    uid = message.from_user.id
    user = ensure_user(uid)

    text = (
        f"{header('KEY INFORMATION', '🔑')}\n\n"
        f"Current key:\n"
        f"<code>{user.get('access_key') or 'NONE'}</code>\n\n"
        f"Time remaining:\n"
        f"<b>{premium_left(uid)}</b>"
        + credit_footer()
    )

    bot.send_message(
        message.chat.id,
        text,
        reply_markup=account_keyboard(),
    )


@bot.message_handler(
    func=lambda m: m.text == "📜 HISTORY"
)
def history(message):

    uid = message.from_user.id
    user = ensure_user(uid)

    entries = user.get(
        "history",
        [],
    )[-10:]

    if entries:
        content = "\n".join(
            f"• {item}"
            for item in entries
        )
    else:
        content = "No activity yet."

    text = (
        f"{header('HISTORY', '📜')}\n\n"
        f"{content}"
        + credit_footer()
    )

    bot.send_message(
        message.chat.id,
        text,
        reply_markup=account_keyboard(),
    )


# ═══════════════════════════════════════════════════════════════
# FEEDBACK
# ═══════════════════════════════════════════════════════════════

@bot.message_handler(
    func=lambda m: m.text == "💬 FEEDBACK"
)
def feedback_start(message):

    uid = message.from_user.id

    user_state[uid] = {
        "action": "feedback"
    }

    bot.send_message(
        message.chat.id,
        f"{header('FEEDBACK', '💬')}\n\n"
        "Send your feedback below.\n"
        "You can send text or a document."
        + credit_footer(),
        reply_markup=cancel_keyboard(),
    )


# ═══════════════════════════════════════════════════════════════
# REDEEM
# ═══════════════════════════════════════════════════════════════

@bot.message_handler(
    func=lambda m: m.text == "🔑 REDEEM KEY"
)
def redeem_start(message):

    uid = message.from_user.id

    user_state[uid] = {
        "action": "redeem"
    }

    bot.send_message(
        message.chat.id,
        f"{header('REDEEM KEY', '🔑')}\n\n"
        "Send your access key.\n\n"
        "Example:\n"
        "<code>NELZ-XXXX-XXXX-XXXX</code>"
        + credit_footer(),
        reply_markup=cancel_keyboard(),
    )


def do_redeem(message, key):

    uid = message.from_user.id

    key = key.strip().upper()

    keys = get_keys()

    if (
        key not in keys
        or not keys[key].get("active")
    ):
        bot.send_message(
            message.chat.id,
            "❌ <b>INVALID KEY</b>\n\n"
            "The key is invalid or inactive."
            + credit_footer(),
            reply_markup=main_keyboard(uid),
        )
        return

    info = keys[key]

    if info.get("used_by"):
        bot.send_message(
            message.chat.id,
            "❌ <b>KEY ALREADY USED</b>"
            + credit_footer(),
            reply_markup=main_keyboard(uid),
        )
        return

    hours = int(
        info.get(
            "hours",
            DEFAULT_KEY_HOURS,
        )
    )

    users = get_users()
    suid = str(uid)

    ensure_user(
        uid,
        message.from_user.username,
    )

    users = get_users()

    current = users[suid].get(
        "access_until",
        0,
    )

    users[suid]["access_until"] = (
        max(current, time.time())
        + hours * 3600
    )

    users[suid]["access_key"] = key
    users[suid]["role"] = "PREMIUM"

    save_users(users)

    keys[key]["used_by"] = uid
    keys[key]["used_at"] = (
        datetime.now().isoformat()
    )
    keys[key]["active"] = False

    save_keys(keys)

    bot.send_message(
        message.chat.id,
        f"{header('ACCESS GRANTED', '✅')}\n\n"
        f"Premium access: <b>{hours}h</b>\n"
        f"Remaining: <b>{premium_left(uid)}</b>\n\n"
        "Enjoy NELZRYZZ GEN."
        + credit_footer(),
        reply_markup=main_keyboard(uid),
    )


# ═══════════════════════════════════════════════════════════════
# DATABASE GENERATOR
# ═══════════════════════════════════════════════════════════════

@bot.message_handler(
    func=lambda m: m.text == "📊 GENERATE DATABASE"
)
def gen_db_start(message):

    uid = message.from_user.id

    if not has_premium(uid):
        bot.send_message(
            message.chat.id,
            "🔒 <b>PREMIUM REQUIRED</b>\n\n"
            "Redeem a key first."
            + credit_footer(),
            reply_markup=main_keyboard(uid),
        )
        return

    cooldowns = get_cooldowns()

    last = cooldowns.get(
        str(uid),
        0,
    )

    remaining = int(
        last
        + GEN_COOLDOWN
        - time.time()
    )

    if remaining > 0:

        minutes, seconds = divmod(
            remaining,
            60,
        )

        bot.send_message(
            message.chat.id,
            f"⏳ <b>GENERATION COOLDOWN</b>\n\n"
            f"Try again in "
            f"<b>{minutes}m {seconds}s</b>."
            + credit_footer(),
            reply_markup=main_keyboard(uid),
        )

        return

    user_state[uid] = {
        "action": "gen_cat"
    }

    bot.send_message(
        message.chat.id,
        f"{header('GENERATE DATABASE', '📊')}\n\n"
        f"Choose a category.\n"
        f"Generation size: <b>{LINES_PER_GEN:,}</b> lines."
        + credit_footer(),
        reply_markup=category_keyboard(),
    )


def do_generate(message, category):

    uid = message.from_user.id

    if category not in CATEGORIES:
        bot.send_message(
            message.chat.id,
            "❌ Invalid category."
            + credit_footer(),
            reply_markup=main_keyboard(uid),
        )
        return

    lines = read_stock_lines(
        category,
        LINES_PER_GEN,
    )

    if not lines:

        bot.send_message(
            message.chat.id,
            f"❌ <b>NO STOCK</b>\n\n"
            f"{CATEGORIES[category]['name']} "
            "is currently empty."
            + credit_footer(),
            reply_markup=main_keyboard(uid),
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
            0,
        ) + 1
    )

    users[suid]["last_gen"] = (
        datetime.now().isoformat()
    )

    users[suid].setdefault(
        "history",
        [],
    ).append(
        f"GEN {CATEGORIES[category]['name']} "
        f"x{len(lines)}"
    )

    save_users(users)

    filename = (
        f"{category}_"
        f"{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        ".txt"
    )

    path = RESULTS_DIR / filename

    with open(
        path,
        "w",
        encoding="utf-8",
    ) as file:
        file.write(
            "\n".join(lines)
            + "\n"
        )

    with open(path, "rb") as file:

        bot.send_document(
            message.chat.id,
            file,
            caption=(
                "╭━━━━━━━━━━━━━━━━━━━━╮\n"
                "      ✅ <b>GENERATION COMPLETE</b>\n"
                "╰━━━━━━━━━━━━━━━━━━━━╯\n\n"
                f"📦 Category: "
                f"<b>{CATEGORIES[category]['name']}</b>\n"
                f"📄 Lines: <b>{len(lines):,}</b>\n"
                f"📊 Remaining: "
                f"<b>{stock_count(category):,}</b>"
                + credit_footer()
            ),
            reply_markup=main_keyboard(uid),
        )

    try:
        path.unlink()
    except Exception:
        pass


# ═══════════════════════════════════════════════════════════════
# TOOLS
# ═══════════════════════════════════════════════════════════════

@bot.message_handler(
    func=lambda m: m.text == "🛠 TOOLS"
)
def tools_menu(message):

    uid = message.from_user.id

    if not has_premium(uid):

        bot.send_message(
            message.chat.id,
            "🔒 Premium required."
            + credit_footer(),
            reply_markup=main_keyboard(uid),
        )

        return

    text = (
        f"{header('TOOLS CENTER', '🛠')}\n\n"

        "🔗 <b>URL REMOVER</b>\n"
        "Remove URLs from text files.\n\n"

        "🧹 <b>DUP CLEANER</b>\n"
        "Remove duplicate lines.\n\n"

        "🔐 <b>PY ENCODER</b>\n"
        "Encode Python source.\n\n"

        "📎 <b>MERGE FILES</b>\n"
        "Combine multiple text files.\n\n"

        "✂ <b>SPLIT FILE</b>\n"
        "Split large text files.\n\n"

        "📥 <b>DOWNLOAD TOOL</b>\n"
        "Download permitted public files.\n\n"

        "📡 <b>MONITOR</b>\n"
        "View active utility jobs.\n\n"

        "🌐 <b>GLOBAL CHAT</b>\n"
        "Send announcements."
        + credit_footer()
    )

    bot.send_message(
        message.chat.id,
        text,
        reply_markup=tools_keyboard(),
    )


# ═══════════════════════════════════════════════════════════════
# URL REMOVER
# ═══════════════════════════════════════════════════════════════

@bot.message_handler(
    func=lambda m: m.text == "🔗 URL REMOVER"
)
def url_remover_start(message):

    uid = message.from_user.id

    user_state[uid] = {
        "action": "url_remove"
    }

    bot.send_message(
        message.chat.id,
        f"{header('URL REMOVER', '🔗')}\n\n"
        "Upload a .txt file.\n"
        "URLs will be removed from every line."
        + credit_footer(),
        reply_markup=cancel_keyboard(),
    )


# ═══════════════════════════════════════════════════════════════
# DUP CLEANER
# ═══════════════════════════════════════════════════════════════

@bot.message_handler(
    func=lambda m: m.text == "🧹 DUP CLEANER"
)
def dup_cleaner_start(message):

    uid = message.from_user.id

    user_state[uid] = {
        "action": "dup_clean"
    }

    bot.send_message(
        message.chat.id,
        f"{header('DUP CLEANER', '🧹')}\n\n"
        "Upload a .txt file.\n"
        "Duplicate lines will be removed."
        + credit_footer(),
        reply_markup=cancel_keyboard(),
    )


# ═══════════════════════════════════════════════════════════════
# PYTHON ENCODER
# ═══════════════════════════════════════════════════════════════

@bot.message_handler(
    func=lambda m: m.text == "🔐 PY ENCODER"
)
def py_encrypt_start(message):

    uid = message.from_user.id

    kb = types.ReplyKeyboardMarkup(
        row_width=2,
        resize_keyboard=True,
    )

    kb.add(
        types.KeyboardButton("1. Base64"),
        types.KeyboardButton("2. ROT13"),
    )

    kb.add(
        types.KeyboardButton("3. Hex"),
        types.KeyboardButton("4. Zlib+B64"),
    )

    kb.add(
        types.KeyboardButton("5. URL Encode"),
        types.KeyboardButton("❌ CANCEL"),
    )

    user_state[uid] = {
        "action": "py_encrypt_method"
    }

    bot.send_message(
        message.chat.id,
        f"{header('PYTHON ENCODER', '🔐')}\n\n"
        "Choose an encoding method.\n\n"
        "1. Base64\n"
        "2. ROT13\n"
        "3. Hex\n"
        "4. Zlib+B64\n"
        "5. URL Encode"
        + credit_footer(),
        reply_markup=kb,
    )


def encrypt_py(
    source: str,
    method: str,
):

    import codecs
    import zlib
    from urllib.parse import quote

    method = method.lower()

    if (
        "base64" in method
        or method.startswith("1")
    ):

        encoded = base64.b64encode(
            source.encode()
        ).decode()

        return (
            "# NELZRYZZ GEN\n"
            "# Created by @nelzryzz\n\n"
            "import base64\n"
            f"exec(base64.b64decode('{encoded}').decode())\n"
        )

    if (
        "rot13" in method
        or method.startswith("2")
    ):

        encoded = codecs.encode(
            source,
            "rot_13",
        )

        return (
            "# NELZRYZZ GEN\n"
            "# Created by @nelzryzz\n\n"
            "import codecs\n"
            f"exec(codecs.decode({encoded!r}, 'rot_13'))\n"
        )

    if (
        "hex" in method
        or method.startswith("3")
    ):

        encoded = source.encode().hex()

        return (
            "# NELZRYZZ GEN\n"
            "# Created by @nelzryzz\n\n"
            "exec(bytes.fromhex("
            f"'{encoded}'"
            ").decode())\n"
        )

    if (
        "zlib" in method
        or method.startswith("4")
    ):

        encoded = base64.b64encode(
            zlib.compress(
                source.encode()
            )
        ).decode()

        return (
            "# NELZRYZZ GEN\n"
            "# Created by @nelzryzz\n\n"
            "import base64\n"
            "import zlib\n"
            "exec(zlib.decompress("
            f"base64.b64decode('{encoded}')"
            ").decode())\n"
        )

    if (
        "url" in method
        or method.startswith("5")
    ):

        encoded = quote(source)

        return (
            "# NELZRYZZ GEN\n"
            "# Created by @nelzryzz\n\n"
            "from urllib.parse import unquote\n"
            f"exec(unquote({encoded!r}))\n"
        )

    return encrypt_py(
        source,
        "base64",
    )


# ═══════════════════════════════════════════════════════════════
# MERGE
# ═══════════════════════════════════════════════════════════════

@bot.message_handler(
    func=lambda m: m.text == "📎 MERGE FILES"
)
def merge_start(message):

    uid = message.from_user.id

    user_state[uid] = {
        "action": "merge",
        "files": [],
    }

    bot.send_message(
        message.chat.id,
        f"{header('MERGE FILES', '📎')}\n\n"
        "Send multiple .txt files.\n"
        "When finished, send <code>/done</code>."
        + credit_footer(),
        reply_markup=cancel_keyboard(),
    )


# ═══════════════════════════════════════════════════════════════
# SPLIT
# ═══════════════════════════════════════════════════════════════

@bot.message_handler(
    func=lambda m: m.text == "✂ SPLIT FILE"
)
def split_start(message):

    uid = message.from_user.id

    user_state[uid] = {
        "action": "split"
    }

    bot.send_message(
        message.chat.id,
        f"{header('SPLIT FILE', '✂️')}\n\n"
        "Upload a .txt file.\n\n"
        "Then choose:\n"
        "<code>5</code> → 5 parts\n"
        "<code>L100</code> → 100 lines per part"
        + credit_footer(),
        reply_markup=cancel_keyboard(),
    )


# ═══════════════════════════════════════════════════════════════
# DOWNLOAD
# ═══════════════════════════════════════════════════════════════

@bot.message_handler(
    func=lambda m: m.text == "📥 DOWNLOAD TOOL"
)
def download_tool(message):

    uid = message.from_user.id

    user_state[uid] = {
        "action": "download"
    }

    bot.send_message(
        message.chat.id,
        f"{header('DOWNLOAD TOOL', '📥')}\n\n"
        "Enter a public file URL.\n\n"
        f"Maximum size: "
        f"<b>{MAX_DOWNLOAD_MB} MB</b>"
        + credit_footer(),
        reply_markup=cancel_keyboard(),
    )


# ═══════════════════════════════════════════════════════════════
# MONITOR
# ═══════════════════════════════════════════════════════════════

@bot.message_handler(
    func=lambda m: m.text == "📡 MONITOR"
)
def monitor_jobs(message):

    if not active_jobs:

        bot.send_message(
            message.chat.id,
            f"{header('MONITOR', '📡')}\n\n"
            "No active jobs."
            + credit_footer(),
            reply_markup=tools_keyboard(),
        )

        return

    lines = []

    for job_id, job in active_jobs.items():

        lines.append(
            f"• <code>{job_id}</code> "
            f"· {job.get('type')} "
            f"· {job.get('status')}"
        )

    text = (
        f"{header('ACTIVE JOBS', '📡')}\n\n"
        + "\n".join(lines)
        + credit_footer()
    )

    bot.send_message(
        message.chat.id,
        text,
        reply_markup=tools_keyboard(),
    )


# ═══════════════════════════════════════════════════════════════
# GLOBAL CHAT
# ═══════════════════════════════════════════════════════════════

@bot.message_handler(
    func=lambda m: m.text == "🌐 GLOBAL CHAT"
)
def global_chat(message):

    uid = message.from_user.id

    user_state[uid] = {
        "action": "global_chat"
    }

    bot.send_message(
        message.chat.id,
        f"{header('GLOBAL CHAT', '🌐')}\n\n"
        f"Maximum message length: "
        f"<b>{MAX_BROADCAST}</b> characters.\n\n"
        "Send your announcement."
        + credit_footer(),
        reply_markup=cancel_keyboard(),
    )


# ═══════════════════════════════════════════════════════════════
# ADMIN PANEL
# ═══════════════════════════════════════════════════════════════

@bot.message_handler(
    func=lambda m: m.text == "👑 ADMIN PANEL"
)
def admin_panel(message):

    uid = message.from_user.id

    if not is_admin(uid):
        return

    text = (
        f"{header('ADMIN PANEL', '👑')}\n\n"

        "📦 Add stock\n"
        "📊 Stock statistics\n"
        "🔑 Create keys\n"
        "🚫 Revoke keys\n"
        "📢 Broadcast\n"
        "👥 User statistics\n\n"

        f"Owner: <b>{OWNER_USERNAME}</b>"
        + credit_footer()
    )

    bot.send_message(
        message.chat.id,
        text,
        reply_markup=admin_keyboard(),
    )


# ═══════════════════════════════════════════════════════════════
# ADD STOCK
# ═══════════════════════════════════════════════════════════════

@bot.message_handler(
    func=lambda m: m.text == "📦 ADD STOCK"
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
        f"{header('ADD STOCK', '📦')}\n\n"
        "Choose the stock category."
        + credit_footer(),
        reply_markup=category_keyboard(),
    )


# ═══════════════════════════════════════════════════════════════
# STOCK STATUS
# ═══════════════════════════════════════════════════════════════

@bot.message_handler(
    func=lambda m: m.text == "📊 STOCK STATUS"
)
def stock_status(message):

    uid = message.from_user.id

    if not is_admin(uid):
        return

    total = 0
    rows = []

    for key, category in CATEGORIES.items():

        count = stock_count(key)
        total += count

        rows.append(
            f"• {category['name']}: "
            f"<b>{count:,}</b>"
        )

    text = (
        f"{header('STOCK STATUS', '📊')}\n\n"
        + "\n".join(rows)
        + "\n\n"
        f"Total: <b>{total:,}</b>"
        + credit_footer()
    )

    bot.send_message(
        message.chat.id,
        text,
        reply_markup=admin_keyboard(),
    )


# ═══════════════════════════════════════════════════════════════
# CREATE KEY
# ═══════════════════════════════════════════════════════════════

@bot.message_handler(
    func=lambda m: m.text == "🔑 CREATE KEY"
)
def create_key_start(message):

    uid = message.from_user.id

    if not is_admin(uid):
        return

    user_state[uid] = {
        "action": "create_key_hours"
    }

    bot.send_message(
        message.chat.id,
        f"{header('CREATE KEY', '🔑')}\n\n"
        "Send the number of hours.\n\n"
        "Examples:\n"
        "<code>1</code>\n"
        "<code>24</code>\n"
        "<code>168</code>"
        + credit_footer(),
        reply_markup=cancel_keyboard(),
    )


# ═══════════════════════════════════════════════════════════════
# REVOKE KEY
# ═══════════════════════════════════════════════════════════════

@bot.message_handler(
    func=lambda m: m.text == "🚫 REVOKE KEY"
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
        f"{header('REVOKE KEY', '🚫')}\n\n"
        "Send the full key."
        + credit_footer(),
        reply_markup=cancel_keyboard(),
    )


# ═══════════════════════════════════════════════════════════════
# BROADCAST
# ═══════════════════════════════════════════════════════════════

@bot.message_handler(
    func=lambda m: m.text == "📢 BROADCAST"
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
        f"{header('BROADCAST', '📢')}\n\n"
        "Send the message to broadcast."
        + credit_footer(),
        reply_markup=cancel_keyboard(),
    )


# ═══════════════════════════════════════════════════════════════
# USER STATS
# ═══════════════════════════════════════════════════════════════

@bot.message_handler(
    func=lambda m: m.text == "👥 USER STATS"
)
def user_stats(message):

    uid = message.from_user.id

    if not is_admin(uid):
        return

    users = get_users()

    total = len(users)

    active = sum(
        1
        for user in users.values()
        if user.get("access_until", 0)
        > time.time()
    )

    generations = sum(
        user.get("generations", 0)
        for user in users.values()
    )

    text = (
        f"{header('USER STATISTICS', '👥')}\n\n"
        f"👤 Total users: <b>{total}</b>\n"
        f"🟢 Premium users: <b>{active}</b>\n"
        f"📊 Generations: <b>{generations}</b>"
        + credit_footer()
    )

    bot.send_message(
        message.chat.id,
        text,
        reply_markup=admin_keyboard(),
    )


# ═══════════════════════════════════════════════════════════════
# CANCEL
# ═══════════════════════════════════════════════════════════════

@bot.message_handler(
    func=lambda m: m.text in (
        "❌ CANCEL",
        "⬅ CANCEL",
    )
)
def cancel(message):

    uid = message.from_user.id

    user_state.pop(
        uid,
        None,
    )

    bot.send_message(
        message.chat.id,
        "❌ <b>CANCELLED</b>"
        + credit_footer(),
        reply_markup=main_keyboard(uid),
    )


# ═══════════════════════════════════════════════════════════════
# DOCUMENT HANDLER
# ═══════════════════════════════════════════════════════════════

@bot.message_handler(
    content_types=["document"]
)
def handle_document(message):

    uid = message.from_user.id

    state = user_state.get(
        uid,
        {},
    )

    action = state.get("action")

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
            errors="ignore",
        )

        lines = [
            line.strip()
            for line in raw.splitlines()
            if line.strip()
        ]

    except Exception as error:

        bot.send_message(
            message.chat.id,
            f"❌ Failed to read file:\n"
            f"<code>{error}</code>"
            + credit_footer(),
        )

        return

    # ─────────────────────────────────────────
    # ADMIN STOCK
    # ─────────────────────────────────────────

    if action == "admin_stock_file":

        category = state.get("category")

        if not category:
            return

        added, skipped = add_stock_lines(
            category,
            lines,
        )

        user_state.pop(uid, None)

        bot.send_message(
            message.chat.id,
            f"{header('STOCK UPDATED', '📦')}\n\n"
            f"Category: "
            f"<b>{CATEGORIES[category]['name']}</b>\n"
            f"Added: <b>{added:,}</b>\n"
            f"Duplicates: <b>{skipped:,}</b>\n"
            f"Total: <b>{stock_count(category):,}</b>"
            + credit_footer(),
            reply_markup=admin_keyboard(),
        )

        return

    # ─────────────────────────────────────────
    # URL REMOVER
    # ─────────────────────────────────────────

    if action == "url_remove":

        url_pattern = re.compile(
            r"https?://\S+|www\.\S+",
            re.IGNORECASE,
        )

        cleaned = [
            url_pattern.sub("", line).strip()
            for line in lines
        ]

        filename = (
            "cleaned_"
            f"{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            ".txt"
        )

        path = RESULTS_DIR / filename

        with open(
            path,
            "w",
            encoding="utf-8",
        ) as file:
            file.write(
                "\n".join(cleaned)
                + "\n"
            )

        with open(path, "rb") as file:

            bot.send_document(
                message.chat.id,
                file,
                caption=(
                    "✅ <b>URL CLEANING COMPLETE</b>\n\n"
                    f"Lines: <b>{len(cleaned):,}</b>"
                    + credit_footer()
                ),
                reply_markup=tools_keyboard(),
            )

        user_state.pop(uid, None)

        try:
            path.unlink()
        except Exception:
            pass

        return

    # ─────────────────────────────────────────
    # DUP CLEANER
    # ─────────────────────────────────────────

    if action == "dup_clean":

        seen = set()
        unique = []

        for line in lines:

            if line not in seen:
                seen.add(line)
                unique.append(line)

        filename = (
            "unique_"
            f"{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            ".txt"
        )

        path = RESULTS_DIR / filename

        with open(
            path,
            "w",
            encoding="utf-8",
        ) as file:
            file.write(
                "\n".join(unique)
                + "\n"
            )

        with open(path, "rb") as file:

            bot.send_document(
                message.chat.id,
                file,
                caption=(
                    "✅ <b>DUPLICATE CLEANING COMPLETE</b>\n\n"
                    f"Original: <b>{len(lines):,}</b>\n"
                    f"Unique: <b>{len(unique):,}</b>\n"
                    f"Removed: "
                    f"<b>{len(lines) - len(unique):,}</b>"
                    + credit_footer()
                ),
                reply_markup=tools_keyboard(),
            )

        user_state.pop(uid, None)

        try:
            path.unlink()
        except Exception:
            pass

        return

    # ─────────────────────────────────────────
    # PYTHON ENCODER
    # ─────────────────────────────────────────

    if action == "py_encrypt_upload":

        method = state.get(
            "method",
            "Base64",
        )

        encrypted = encrypt_py(
            raw,
            method,
        )

        filename = (
            "encoded_"
            f"{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            ".py"
        )

        path = RESULTS_DIR / filename

        with open(
            path,
            "w",
            encoding="utf-8",
        ) as file:
            file.write(encrypted)

        with open(path, "rb") as file:

            bot.send_document(
                message.chat.id,
                file,
                caption=(
                    "✅ <b>PYTHON ENCODING COMPLETE</b>\n\n"
                    f"Method: <b>{method}</b>"
                    + credit_footer()
                ),
                reply_markup=tools_keyboard(),
            )

        user_state.pop(uid, None)

        try:
            path.unlink()
        except Exception:
            pass

        return

    # ─────────────────────────────────────────
    # SPLIT
    # ─────────────────────────────────────────

    if action == "split":

        user_state[uid] = {
            "action": "split_num",
            "lines": lines,
        }

        bot.send_message(
            message.chat.id,
            f"📄 Received "
            f"<b>{len(lines):,}</b> lines.\n\n"
            "Send number of parts or use "
            "<code>L100</code> format."
            + credit_footer(),
        )

        return

    # ─────────────────────────────────────────
    # MERGE
    # ─────────────────────────────────────────

    if action == "merge":

        state.setdefault(
            "files",
            [],
        ).append(lines)

        bot.send_message(
            message.chat.id,
            f"📎 File added.\n\n"
            f"Files: "
            f"<b>{len(state['files'])}</b>\n"
            f"Lines: "
            f"<b>{len(lines):,}</b>\n\n"
            "Send another file or "
            "<code>/done</code>."
            + credit_footer(),
        )

        return


# ═══════════════════════════════════════════════════════════════
# TEXT ROUTER
# ═══════════════════════════════════════════════════════════════

@bot.message_handler(
    func=lambda m: True,
    content_types=["text"],
)
def text_router(message):

    uid = message.from_user.id

    text = (
        message.text or ""
    ).strip()

    state = user_state.get(
        uid,
        {},
    )

    action = state.get("action")

    # ─────────────────────────────────────────
    # FLOOD CONTROL
    # ─────────────────────────────────────────

    if (
        not flood_ok(uid)
        and action is None
    ):

        bot.reply_to(
            message,
            "⏳ Please wait a moment."
            + credit_footer(),
        )

        return

    # ─────────────────────────────────────────
    # CATEGORY
    # ─────────────────────────────────────────

    if action in (
        "gen_cat",
        "admin_stock_cat",
    ):

        name_map = {
            category["name"]: key
            for key, category
            in CATEGORIES.items()
        }

        if text not in name_map:
            return

        category = name_map[text]

        if action == "gen_cat":

            do_generate(
                message,
                category,
            )

            user_state.pop(
                uid,
                None,
            )

            return

        if action == "admin_stock_cat":

            user_state[uid] = {
                "action": "admin_stock_file",
                "category": category,
            }

            bot.send_message(
                message.chat.id,
                f"📦 Category selected:\n"
                f"<b>{text}</b>\n\n"
                "Now upload the .txt file."
                + credit_footer(),
                reply_markup=cancel_keyboard(),
            )

            return

    # ─────────────────────────────────────────
    # REDEEM
    # ─────────────────────────────────────────

    if action == "redeem":

        do_redeem(
            message,
            text,
        )

        user_state.pop(
            uid,
            None,
        )

        return

    # ─────────────────────────────────────────
    # CREATE KEY
    # ─────────────────────────────────────────

    if action == "create_key_hours":

        try:

            hours = int(text)

            if hours <= 0:
                raise ValueError

            key = generate_key(
                hours
            )

            bot.send_message(
                message.chat.id,
                f"{header('KEY CREATED', '🔑')}\n\n"
                f"Duration: <b>{hours}h</b>\n\n"
                f"<code>{key}</code>"
                + credit_footer(),
                reply_markup=admin_keyboard(),
            )

        except ValueError:

            bot.send_message(
                message.chat.id,
                "❌ Send a valid positive number."
                + credit_footer(),
            )

        user_state.pop(
            uid,
            None,
        )

        return

    # ─────────────────────────────────────────
    # REVOKE KEY
    # ─────────────────────────────────────────

    if action == "revoke_key":

        keys = get_keys()

        key = text.upper()

        if key in keys:

            keys[key]["active"] = False

            save_keys(keys)

            response = (
                "🚫 Key revoked:\n"
                f"<code>{key}</code>"
            )

        else:

            response = "❌ Key not found."

        bot.send_message(
            message.chat.id,
            response + credit_footer(),
            reply_markup=admin_keyboard(),
        )

        user_state.pop(
            uid,
            None,
        )

        return

    # ─────────────────────────────────────────
    # BROADCAST
    # ─────────────────────────────────────────

    if action == "broadcast":

        if len(text) > MAX_BROADCAST:

            bot.send_message(
                message.chat.id,
                f"❌ Maximum "
                f"{MAX_BROADCAST} characters."
                + credit_footer(),
            )

            return

        users = get_users()

        sent = 0

        for user_id in users:

            try:

                bot.send_message(
                    int(user_id),
                    f"📢 <b>ANNOUNCEMENT</b>\n\n"
                    f"{text}"
                    + credit_footer(),
                )

                sent += 1

            except Exception:
                pass

        bot.send_message(
            message.chat.id,
            f"✅ Broadcast completed.\n"
            f"Sent: <b>{sent}</b>"
            + credit_footer(),
            reply_markup=admin_keyboard(),
        )

        user_state.pop(
            uid,
            None,
        )

        return

    # ─────────────────────────────────────────
    # FEEDBACK
    # ─────────────────────────────────────────

    if action == "feedback":

        for admin_id in ADMIN_IDS:

            try:

                bot.send_message(
                    admin_id,
                    "💬 <b>NEW FEEDBACK</b>\n\n"
                    f"User ID: <code>{uid}</code>\n"
                    f"Username: "
                    f"@{message.from_user.username or 'none'}\n\n"
                    f"{text}"
                )

            except Exception:
                pass

        bot.send_message(
            message.chat.id,
            "✅ <b>FEEDBACK SENT</b>\n\n"
            "Thank you for your feedback."
            + credit_footer(),
            reply_markup=account_keyboard(),
        )

        user_state.pop(
            uid,
            None,
        )

        return

    # ─────────────────────────────────────────
    # DOWNLOAD
    # ─────────────────────────────────────────

    if action == "download":

        url = text

        if not re.match(
            r"^https?://",
            url,
            re.IGNORECASE,
        ):

            bot.send_message(
                message.chat.id,
                "❌ Invalid HTTP/HTTPS URL."
                + credit_footer(),
            )

            return

        try:

            response = requests.get(
                url,
                timeout=30,
                stream=True,
                allow_redirects=True,
            )

            response.raise_for_status()

            content_length = int(
                response.headers.get(
                    "content-length",
                    0,
                )
            )

            if (
                content_length
                > MAX_DOWNLOAD_MB * 1024 * 1024
            ):

                bot.send_message(
                    message.chat.id,
                    "❌ File exceeds the size limit."
                    + credit_footer(),
                )

                return

            filename = (
                url.rstrip("/")
                .split("/")[-1]
                or "download.bin"
            )

            filename = re.sub(
                r"[^a-zA-Z0-9._-]",
                "_",
                filename,
            )

            path = RESULTS_DIR / filename

            downloaded_size = 0

            with open(
                path,
                "wb",
            ) as file:

                for chunk in response.iter_content(
                    chunk_size=8192
                ):

                    if not chunk:
                        continue

                    downloaded_size += len(chunk)

                    if (
                        downloaded_size
                        > MAX_DOWNLOAD_MB
                        * 1024
                        * 1024
                    ):

                        raise ValueError(
                            "File exceeded maximum size."
                        )

                    file.write(chunk)

            with open(
                path,
                "rb",
            ) as file:

                bot.send_document(
                    message.chat.id,
                    file,
                    caption=(
                        "✅ <b>DOWNLOAD COMPLETE</b>\n\n"
                        f"File: <b>{filename}</b>"
                        + credit_footer()
                    ),
                    reply_markup=tools_keyboard(),
                )

            path.unlink(
                missing_ok=True
            )

        except Exception as error:

            bot.send_message(
                message.chat.id,
                "❌ <b>DOWNLOAD FAILED</b>\n\n"
                f"<code>{error}</code>"
                + credit_footer(),
            )

        user_state.pop(
            uid,
            None,
        )

        return

    # ─────────────────────────────────────────
    # GLOBAL CHAT
    # ─────────────────────────────────────────

    if action == "global_chat":

        if len(text) > MAX_BROADCAST:

            bot.send_message(
                message.chat.id,
                f"❌ Maximum "
                f"{MAX_BROADCAST} characters."
                + credit_footer(),
            )

            return

        users = get_users()

        sent = 0

        for user_id in users:

            try:

                bot.send_message(
                    int(user_id),
                    "🌐 <b>GLOBAL ANNOUNCEMENT</b>\n\n"
                    + text
                    + credit_footer(),
                )

                sent += 1

            except Exception:
                pass

        bot.send_message(
            message.chat.id,
            f"✅ Announcement sent.\n"
            f"Users reached: <b>{sent}</b>"
            + credit_footer(),
            reply_markup=tools_keyboard(),
        )

        user_state.pop(
            uid,
            None,
        )

        return

    # ─────────────────────────────────────────
    # PYTHON ENCODER METHOD
    # ─────────────────────────────────────────

    if action == "py_encrypt_method":

        user_state[uid] = {
            "action": "py_encrypt_upload",
            "method": text,
        }

        bot.send_message(
            message.chat.id,
            f"🔐 Method selected:\n"
            f"<b>{text}</b>\n\n"
            "Now upload the Python file."
            + credit_footer(),
            reply_markup=cancel_keyboard(),
        )

        return

    # ─────────────────────────────────────────
    # SPLIT
    # ─────────────────────────────────────────

    if action == "split_num":

        lines = state.get(
            "lines",
            [],
        )

        try:

            if text.upper().startswith("L"):

                per_part = int(
                    text[1:]
                )

                if per_part <= 0:
                    raise ValueError

                parts = [
                    lines[index:index + per_part]
                    for index in range(
                        0,
                        len(lines),
                        per_part,
                    )
                ]

            else:

                parts_count = int(text)

                if (
                    parts_count <= 0
                    or parts_count > len(lines)
                ):
                    raise ValueError

                per_part = (
                    len(lines)
                    + parts_count
                    - 1
                ) // parts_count

                parts = [
                    lines[index:index + per_part]
                    for index in range(
                        0,
                        len(lines),
                        per_part,
                    )
                ]

            for index, part in enumerate(
                parts,
                start=1,
            ):

                filename = (
                    f"part_{index}.txt"
                )

                path = (
                    RESULTS_DIR
                    / filename
                )

                with open(
                    path,
                    "w",
                    encoding="utf-8",
                ) as file:

                    file.write(
                        "\n".join(part)
                        + "\n"
                    )

                with open(
                    path,
                    "rb",
                ) as file:

                    bot.send_document(
                        message.chat.id,
                        file,
                        caption=(
                            f"✂ Part "
                            f"<b>{index}/{len(parts)}</b>"
                            + credit_footer()
                        ),
                    )

                path.unlink(
                    missing_ok=True
                )

            bot.send_message(
                message.chat.id,
                f"✅ <b>SPLIT COMPLETE</b>\n\n"
                f"Created: <b>{len(parts)}</b> files."
                + credit_footer(),
                reply_markup=tools_keyboard(),
            )

        except Exception:

            bot.send_message(
                message.chat.id,
                "❌ Invalid split value."
                + credit_footer(),
            )

            return

        user_state.pop(
            uid,
            None,
        )

        return

    # ─────────────────────────────────────────
    # MERGE DONE
    # ─────────────────────────────────────────

    if (
        text == "/done"
        and action == "merge"
    ):

        files = state.get(
            "files",
            [],
        )

        if not files:

            bot.send_message(
                message.chat.id,
                "❌ No files received."
                + credit_footer(),
            )

            return

        merged = []

        for file_lines in files:
            merged.extend(file_lines)

        filename = (
            "merged_"
            f"{datetime.now().strftime('%Y%m%d_%H%M%S')}"
            ".txt"
        )

        path = RESULTS_DIR / filename

        with open(
            path,
            "w",
            encoding="utf-8",
        ) as file:

            file.write(
                "\n".join(merged)
                + "\n"
            )

        with open(
            path,
            "rb",
        ) as file:

            bot.send_document(
                message.chat.id,
                file,
                caption=(
                    "📎 <b>MERGE COMPLETE</b>\n\n"
                    f"Files: <b>{len(files)}</b>\n"
                    f"Lines: <b>{len(merged):,}</b>"
                    + credit_footer()
                ),
                reply_markup=tools_keyboard(),
            )

        path.unlink(
            missing_ok=True
        )

        user_state.pop(
            uid,
            None,
        )

        return


# ═══════════════════════════════════════════════════════════════
# ERROR HANDLER
# ═══════════════════════════════════════════════════════════════

@bot.message_handler(
    content_types=[
        "photo",
        "video",
        "audio",
        "voice",
        "sticker",
    ]
)
def unsupported_content(message):

    bot.send_message(
        message.chat.id,
        "ℹ️ This content type isn't supported "
        "by the current utility."
        + credit_footer(),
    )


# ═══════════════════════════════════════════════════════════════
# RUN
# ═══════════════════════════════════════════════════════════════

if __name__ == "__main__":

    print("=" * 60)
    print("       ✦ NELZRYZZ GEN ✦")
    print("       Premium Generator & Utility Bot")
    print("       Created by @nelzryzz")
    print("=" * 60)

    print(
        f"Admin IDs: {len(ADMIN_IDS)}"
    )

    print(
        f"Categories: {len(CATEGORIES)}"
    )

    print(
        "Bot starting..."
    )

    bot.infinity_polling(
        timeout=60,
        long_polling_timeout=60,
    )