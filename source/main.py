import asyncio
import logging
import sqlite3
import os
import re
import json
import time
import unicodedata
import html
from urllib.parse import quote, urlsplit
from decimal import Decimal, ROUND_DOWN
from datetime import datetime, timedelta
from typing import Optional

import aiohttp
from aiogram import Bot, Dispatcher, F, Router
from aiogram.types import (
    Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, FSInputFile,
    ChatMemberUpdated, ChatJoinRequest,
)
from aiogram.types import WebAppInfo
from aiogram.filters import Command, CommandStart
from aiogram.enums import ParseMode
from aiogram.client.default import DefaultBotProperties
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage

from telethon import TelegramClient, events
from telethon.sessions import StringSession

# ==================== НАСТРОЙКИ ====================
BOT_TOKEN = os.getenv("BOT_TOKEN") or '9106492375:AAEM6PmK5uKgCW8CaqLg8yRDQiwc_DDqh90'
MINI_APP_URL = os.getenv("MINI_APP_URL") or "https://awsdawdoiad.bothost.tech"
ADMIN_IDS = [6893832048]
MAIN_CHANNEL_ID = -1003800011531  # Канал для отзывов

CHANNELS = {
    "caucasus":   -1003801269771,   # 🍑 Подвал Кавказа
    "russia":     -1004342119107,   # 🍆 Подвал России
    "chechnya":   -1004478182489,   # 🔥 Чечня
    "dagestan":   -1003530924179,   # 💦 Дагестан
    "ingushetia": -1004469088599,   # 🍒 Ингушетия
    "osetia":     -1004410847385,   # 🥵 Осетия / Грузия
    "ttgirls":    0,                # ТТ Девушку — ВСТАВЬ ID ПРИВАТ-КАНАЛА
}
BUNDLE_KEY = "all"
BUNDLE_KEYS = [k for k in CHANNELS.keys() if k != "ttgirls"]
BUNDLE_OLD_PRICE = 1308
TT_KEY = "ttgirls"

SUPPORT_USERNAME = "Gps_support"
CARD_NUMBER = "2202208423992776"
CARD_NUMBER_TT = "2204320984414906"  # карта только для тарифа «ТТ Девушку»
LINK_COOLDOWN_SECONDS = 300
LINK_EXPIRE_SECONDS = 5 * 3600  # 5 часов

CRYPTO_BOT_TOKEN = "633186:AAoDGrosq0gKZkut7gjiNhCZNcDmM0n6Gn8"
STARS_BOT_URL = "https://t.me/Gpsstarstbot"
STARS_PROVIDER_BOT = "gpsstarstbot"
# Имя именно того бота, который отправляет уведомление владельцу.
STARS_NOTICE_BOT = os.getenv("STARS_NOTICE_BOT", "Gpsstarstbot").strip().lstrip("@")

# Telethon — аккаунт, на который приходят уведомления о покупках
API_ID = 38260201
API_HASH = "5a56d7dcb4a2cf12951765b478029fed"
SESSION_STRING = "1ApWapzMBu6O0VXkiAW11MhtH8ncazofhnFyCY8nea7hKO0-pNmjJVCLURXAkbzGfbaTuxzGm-6th3nV5j2LlpLPFjTTRIJCg0SUs3FJznEIe5X8vnGryrczFsf11pD_8g443zFDCNZHOfJBNiAKFgfns6I2pbhm9l8SHLGHPHImSEhMYsFQZnhY_DA5NpOVJ2m-KB5uGeZESA9vlt4n3h6tfgcOuFrqp_3UKoz1hLxDMZgjR0nxDszLeEsiuAPBlZX04tpSFFMAEV30f0R7080bq5kgFUtTsjjI2ld298k57biD616cF7t3ttwBmIXk-ZGTw1se-Naxot2AWfgrMTzWvFB6Fbso="

STAR_PAYMENT_TTL_SECONDS = 600  # 10 минут

# Platega — оплата картой или через СБП
PLATEGA_MERCHANT_ID = "c696eff9-bffd-4b9d-8ca5-122975f63a4c"
PLATEGA_SECRET = "IN6aVNSJb9v6YZaieA06rL2jF7BZDxWkOJ26OMvE941aRuHQ7n5eSd3U2eGTX9y3lTjNpKsqONZlMwWk384yZ944jIfkyR54u7l3"
PLATEGA_BASE_URL = "https://app.platega.io"
PLATEGA_METHODS = {"sbp": 2, "card": 10}          # 2 = СБП (QR), 10 = карты РФ
PLATEGA_METHOD_TITLES = {"sbp": "СБП", "card": "Картой"}
PLATEGA_INVOICE_TTL_SECONDS = 10 * 60             # время на оплату счёта
PLATEGA_LIMIT_COUNT = 2                           # сколько счетов можно создать
PLATEGA_LIMIT_WINDOW_SECONDS = 30 * 60            # за это время
PLATEGA_LATE_GRACE_SECONDS = 30 * 60              # досмотр оплаты уже закрытого счёта

TARIFF_CONTENT = {
    "caucasus":   (4120, 820),
    "russia":     (2870, 540),
    "chechnya":   (296, 185),
    "dagestan":   (3010, 560),
    "ingushetia": (1840, 360),
    "osetia":     (1520, 290),
    "all":        (13656, 2755),
    "ttgirls":    (100, 57),
}

TT_GIRLS = [
    {"name": "Mantix", "videos": 57, "photos": 13, "mark": "✦",
     "description": "Mantix · подборка с ТТ.\n57 видео и 13 фото."},
    {"name": "мошка", "videos": 34, "photos": 27, "mark": "✧",
     "description": "мошка · подборка с ТТ.\n34 видео и 27 фото."},
    {"name": "Алихаджиева Хеда", "videos": 9, "photos": 17, "mark": "★",
     "description": "Алихаджиева Хеда · подборка с ТТ.\n9 видео и 17 фото."},
]


def card_number_for(tariff_key: Optional[str]) -> str:
    if tariff_key == TT_KEY:
        return (db.get_setting("card_number_tt") or CARD_NUMBER_TT).strip()
    return (db.get_setting("card_number") or CARD_NUMBER).strip()


def owner_crypto_token() -> str:
    return (db.get_setting("crypto_bot_token") or CRYPTO_BOT_TOKEN).strip()


def owner_stars_username() -> str:
    return (db.get_setting("stars_username") or SUPPORT_USERNAME).lstrip("@").strip() or SUPPORT_USERNAME


def owner_stars_bot_url() -> str:
    return (db.get_setting("stars_bot_url") or STARS_BOT_URL).strip()


def priced_tariff(user_id: int, tariff: dict, promo_applied: Optional[dict] = None):
    """Цена с учётом партнёрской ссылки и промокода. Карта — со скидкой, крипта/stars — база партнёра."""
    partner = db.get_user_partner(user_id)
    price = int(tariff.get("price") or 0)
    usd = float(tariff.get("price_usd") or 0)
    stars = int(tariff.get("price_stars") or 0)
    if partner:
        ov = db.get_partner_price(partner["id"], tariff.get("key"))
        if ov:
            if ov.get("price") is not None:
                price = int(ov["price"])
            if ov.get("price_usd") is not None:
                usd = float(ov["price_usd"])
            if ov.get("price_stars") is not None:
                stars = int(ov["price_stars"])
    card_price = price
    if promo_applied:
        card_price = int(price * (100 - int(promo_applied["discount_percent"])) / 100)
    return partner, card_price, usd, stars


def card_for_user(user_id: int, tariff_key: Optional[str]) -> str:
    partner = db.get_user_partner(user_id)
    if partner:
        if tariff_key == TT_KEY and (partner.get("card_number_tt") or "").strip():
            return str(partner["card_number_tt"]).strip()
        if (partner.get("card_number") or "").strip():
            return str(partner["card_number"]).strip()
    return card_number_for(tariff_key)


def crypto_token_for_user(user_id: int) -> str:
    partner = db.get_user_partner(user_id)
    if partner and (partner.get("crypto_token") or "").strip():
        return str(partner["crypto_token"]).strip()
    return owner_crypto_token()


def stars_username_for_user(user_id: int) -> str:
    partner = db.get_user_partner(user_id)
    if partner and (partner.get("stars_username") or "").strip():
        return str(partner["stars_username"]).lstrip("@").strip()
    return owner_stars_username()


def stars_url_for_user(user_id: int) -> str:
    partner = db.get_user_partner(user_id)
    if partner and (partner.get("stars_bot_url") or "").strip():
        return str(partner["stars_bot_url"]).strip()
    return owner_stars_bot_url()


def channel_id_for(tariff_key: str) -> Optional[int]:
    if tariff_key == TT_KEY:
        raw = db.get_setting("tt_channel_id")
        if raw:
            try:
                val = int(str(raw).strip())
                if val:
                    return val
            except ValueError:
                pass
    cid = CHANNELS.get(tariff_key)
    return cid if cid else None


def _short_count(n: int) -> str:
    if n >= 1000:
        return f"{n / 1000:.1f}".rstrip("0").rstrip(".") + "к"
    return str(n)


def get_tariff_content(tariff: dict) -> tuple[int, int]:
    key = tariff.get("key") if isinstance(tariff, dict) else None
    if key == TT_KEY:
        try:
            videos, photos = db.tt_totals()
            if videos or photos:
                return int(videos), int(photos)
        except Exception:
            pass
    videos = tariff.get("videos") if isinstance(tariff, dict) else None
    photos = tariff.get("photos") if isinstance(tariff, dict) else None
    if videos and photos:
        return int(videos), int(photos)
    return TARIFF_CONTENT.get(key, (0, 0))


def _tariff_sort_key(tariff: dict) -> tuple:
    key = tariff.get("key")
    if key == BUNDLE_KEY:
        return (0, 0)
    if key == TT_KEY:
        return (1, 0)
    return (2, tariff.get("name") or "")


TARIFF_SHORT = {
    "caucasus": "Кавказ",
    "russia": "Россия",
    "chechnya": "Чечня",
    "dagestan": "Дагестан",
    "ingushetia": "Ингушетия",
    "osetia": "Осетия",
    "all": "Все сразу",
    "ttgirls": "ТТ Девушку",
}

# Premium custom emoji (owner Premium / Bot API 9.4+)
PE = {
    "settings": "5870982283724328568",
    "profile": "5870994129244131212",
    "people": "5870772616305839506",
    "person_ok": "5891207662678317861",
    "person_no": "5893192487324880883",
    "file": "5870528606328852614",
    "smile": "5870764288364252592",
    "growth": "5870930636742595124",
    "stats": "5870921681735781843",
    "home": "5873147866364514353",
    "lock": "6037249452824072506",
    "unlock": "6037496202990194718",
    "megaphone": "6039422865189638057",
    "check": "5870633910337015697",
    "cross": "5870657884844462243",
    "pencil": "5870676941614354370",
    "trash": "5870875489362513438",
    "down": "5893057118545646106",
    "clip": "6039451237743595514",
    "link": "5769289093221454192",
    "info": "6028435952299413210",
    "bot": "6030400221232501136",
    "eye": "6037397706505195857",
    "hidden": "6037243349675544634",
    "send": "5963103826075456248",
    "download": "6039802767931871481",
    "bell": "6039486778597970865",
    "gift": "6032644646587338669",
    "clock": "5983150113483134607",
    "party": "6041731551845159060",
    "font": "5870801517140775623",
    "write": "5870753782874246579",
    "media": "6035128606563241721",
    "pin": "6042011682497106307",
    "wallet": "5769126056262898415",
    "box": "5884479287171485878",
    "cryptobot": "5260752406890711732",
    "calendar": "5890937706803894250",
    "tag": "5886285355279193209",
    "time": "5775896410780079073",
    "apps": "5778672437122045013",
    "brush": "6050679691004612757",
    "add_text": "5771851822897566479",
    "format": "5778479949572738874",
    "coin": "5904462880941545555",
    "send_money": "5890848474563352982",
    "recv_money": "5879814368572478751",
    "code": "5940433880585605708",
    "loading": "5345906554510012647",
    "fire": "6032644646587338669",
    "heart": "5870764288364252592",
}

TARIFF_ICON = {
    "caucasus": PE["media"],
    "russia": PE["media"],
    "chechnya": PE["gift"],
    "dagestan": PE["media"],
    "ingushetia": PE["media"],
    "osetia": PE["media"],
    "all": PE["box"],
    "ttgirls": PE["smile"],
}


# Только одиночный BMP-символ: иначе Telegram даёт ENTITY_TEXT_INVALID
PE_FALLBACK = {
    "settings": "⚙", "profile": "👤", "people": "👥", "person_ok": "✅",
    "person_no": "❌", "file": "📁", "smile": "☺", "growth": "📈",
    "stats": "📊", "home": "🏠", "lock": "🔒", "unlock": "🔓",
    "megaphone": "📢", "check": "✅", "cross": "❌", "pencil": "✎",
    "trash": "🗑", "down": "⬅️", "clip": "📎", "link": "🔗",
    "info": "ℹ", "bot": "🤖", "eye": "👁", "hidden": "👁",
    "send": "📤", "download": "📥", "bell": "🔔", "gift": "🎁",
    "clock": "⏰", "party": "🎉", "font": "🔗", "write": "✍",
    "media": "🖼", "pin": "📍", "wallet": "👛", "box": "📦",
    "cryptobot": "👾", "calendar": "📅", "tag": "🏷", "time": "🕓",
    "apps": "📦", "brush": "🖌", "add_text": "✍", "format": "↔",
    "coin": "💰", "send_money": "💰", "recv_money": "💰",
    "code": "🔧", "loading": "🔄",
    "fire": "🔥", "heart": "❤️",
}


def _bmp_one(text: str) -> str:
    """Telegram требует ровно один BMP-символ внутри <tg-emoji>."""
    if not text:
        return "☺"
    for ch in text:
        if 0x20 <= ord(ch) <= 0xFFFF:
            return ch
    return "☺"


def tg_e(key_or_id: str, fallback: Optional[str] = None) -> str:
    # В тексте сообщений <tg-emoji> даёт ENTITY_TEXT_INVALID.
    # Премиум-иконки остаются на кнопках (icon_custom_emoji_id).
    return fallback or PE_FALLBACK.get(key_or_id, "•") or "•"


def plain_e(key_or_id: str) -> str:
    return _bmp_one(PE_FALLBACK.get(key_or_id, "☺"))


_PE_TOKEN_RE = re.compile(r"(?::([a-z0-9_]+):|\{([a-z0-9_]+)\})", re.IGNORECASE)


def apply_pe(text: Optional[str]) -> str:
    """Заменяет :heart: и {fire} на premium-эмодзи в HTML."""
    if not text:
        return ""

    def _repl(match: re.Match) -> str:
        key = (match.group(1) or match.group(2) or "").lower()
        if key in PE:
            return tg_e(key)
        return match.group(0)

    return _PE_TOKEN_RE.sub(_repl, text)


def has_pe_shortcodes(text: Optional[str]) -> bool:
    if not text:
        return False
    for match in _PE_TOKEN_RE.finditer(text):
        key = (match.group(1) or match.group(2) or "").lower()
        if key in PE:
            return True
    return False


def pe_cheatsheet() -> str:
    keys = list(PE.keys())
    lines = [
        f"{tg_e('smile')} <b>Премиум-эмодзи в тексте</b>",
        "",
        "Пиши шорткод — бот подставит эмодзи:",
        "<code>:heart:</code> или <code>{fire}</code>",
        "",
    ]
    chunk = []
    for key in keys:
        chunk.append(f"<code>:{key}:</code>")
        if len(chunk) == 3:
            lines.append(" · ".join(chunk))
            chunk = []
    if chunk:
        lines.append(" · ".join(chunk))
    lines.append("")
    lines.append("Работает в рассылке, отзывах по расписанию и /tell.")
    lines.append("Можно вставлять прем-эмодзи прямо из Telegram — они сохранятся.")
    return "\n".join(lines)


# Обычные эмодзи на кнопках (премиум-иконки без Premium у владельца бота не показываются).
# Если нужны премиум-иконки — поставь BUTTON_PREMIUM_ICONS = True.
BUTTON_PREMIUM_ICONS = False

BTN_EMOJI = {
    "settings": "⚙️", "profile": "👤", "people": "👥", "person_ok": "✅", "person_no": "❌",
    "file": "📋", "smile": "😊", "growth": "📈", "stats": "📊", "home": "🏠",
    "lock": "🔒", "unlock": "🔓", "megaphone": "📢", "check": "✅", "cross": "❌",
    "pencil": "✏️", "trash": "🗑", "down": "⬅️", "clip": "📎", "link": "🔗",
    "info": "ℹ️", "bot": "🤖", "eye": "👁", "hidden": "🙈", "send": "📤",
    "download": "📥", "bell": "🔔", "gift": "🎁", "clock": "⏰", "party": "🎉",
    "font": "🔤", "write": "✍️", "media": "🔥", "pin": "📍", "wallet": "💳",
    "box": "📦", "cryptobot": "🪙", "calendar": "📅", "tag": "🏷", "time": "🕓",
    "apps": "📦", "brush": "🖌", "add_text": "➕", "format": "↔️", "coin": "💰",
    "send_money": "💸", "recv_money": "💵", "code": "🔧", "loading": "🔄",
    "fire": "🔥", "heart": "❤️",
}
_PE_ID_TO_KEY = {}
for _k, _v in PE.items():
    _PE_ID_TO_KEY[str(_v)] = _k


def _icon_id(icon: Optional[str]) -> Optional[str]:
    if not icon:
        return None
    return str(PE.get(icon, icon))


def _btn_emoji(icon: Optional[str], text: str) -> str:
    """Эмодзи-префикс для кнопки. Пусто, если текст уже начинается с эмодзи/символа."""
    if not icon:
        return ""
    first = (text or " ")[0]
    if unicodedata.category(first)[0] in ("L", "N"):
        key = icon if icon in BTN_EMOJI else _PE_ID_TO_KEY.get(str(icon), "")
        if text.strip().lower() == "нет":
            return "❌"
        return BTN_EMOJI.get(key, "")
    return ""


def ibtn(text: str, icon: Optional[str] = None, **kwargs) -> InlineKeyboardButton:
    emoji = _btn_emoji(icon, text)
    payload = {"text": f"{emoji} {text}" if emoji else text, **kwargs}
    eid = _icon_id(icon) if BUTTON_PREMIUM_ICONS else None
    if eid:
        payload["icon_custom_emoji_id"] = eid
    try:
        return InlineKeyboardButton.model_validate(payload)
    except Exception:
        try:
            return InlineKeyboardButton(**payload)
        except TypeError:
            payload.pop("icon_custom_emoji_id", None)
            fb = PE_FALLBACK.get(icon or "", "")
            if fb:
                payload["text"] = f"{fb} {text}"
            return InlineKeyboardButton(**payload)


def _num(n: int) -> str:
    return f"{int(n):,}".replace(",", " ")


# «Шрифт» для телефона: Unicode Mathematical Sans/Mono.
# Telegram свои TTF не принимает, зато эти символы на iOS/Android
# рисуются отдельной гарнитурой и выглядят как другой шрифт.
_FONT_SRC = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
_FONT_SANS_BOLD = (
    "𝗔𝗕𝗖𝗗𝗘𝗙𝗚𝗛𝗜𝗝𝗞𝗟𝗠𝗡𝗢𝗣𝗤𝗥𝗦𝗧𝗨𝗩𝗪𝗫𝗬𝗭"
    "𝗮𝗯𝗰𝗱𝗲𝗳𝗴𝗵𝗶𝗷𝗸𝗹𝗺𝗻𝗼𝗽𝗾𝗿𝘀𝘁𝘂𝘃𝘄𝘅𝘆𝘇"
    "𝟬𝟭𝟮𝟯𝟰𝟱𝟲𝟳𝟴𝟵"
)
_FONT_MONO = (
    "𝙰𝙱𝙲𝙳𝙴𝙵𝙶𝙷𝙸𝙹𝙺𝙻𝙼𝙽𝙾𝙿𝚀𝚁𝚂𝚃𝚄𝚅𝚆𝚇𝚈𝚉"
    "𝚊𝚋𝚌𝚍𝚎𝚏𝚐𝚑𝚒𝚓𝚔𝚕𝚖𝚗𝚘𝚙𝚚𝚛𝚜𝚝𝚞𝚟𝚠𝚡𝚢𝚣"
    "𝟶𝟷𝟸𝟹𝟺𝟻𝟼𝟽𝟾𝟿"
)
_SANS_BOLD = str.maketrans(_FONT_SRC, _FONT_SANS_BOLD)
_MONO = str.maketrans(_FONT_SRC, _FONT_MONO)

# Кириллица, которая совпадает по виду с латиницей — тоже в тот же шрифт
_CYR_TO_LAT = str.maketrans({
    "А": "A", "В": "B", "Е": "E", "К": "K", "М": "M", "Н": "H",
    "О": "O", "Р": "P", "С": "C", "Т": "T", "Х": "X",
    "а": "a", "е": "e", "о": "o", "р": "p", "с": "c", "у": "y", "х": "x",
})


def font_title(text: str) -> str:
    return text.translate(_CYR_TO_LAT).translate(_SANS_BOLD)


def font_num(n: int) -> str:
    return _num(n).translate(_MONO)


def font_mono(text: str) -> str:
    return text.translate(_MONO)


def format_tariff_button(name: str, price: int, videos: int, photos: int, bought: bool = False, key: str = "") -> str:
    short = TARIFF_SHORT.get(key) or name
    mark = " +" if bought else ""
    return f"{short} · {price}₽{mark}"


TARIFF_PLAIN = {
    "caucasus": "КАВКАЗ",
    "russia": "РОССИЯ",
    "chechnya": "ЧЕЧНЯ",
    "dagestan": "ДАГЕСТАН",
    "ingushetia": "ИНГУШЕТИЯ",
    "osetia": "ОСЕТИЯ / ГРУЗИЯ",
    "all": "ВСЕ СРАЗУ",
    "ttgirls": "ТТ ДЕВУШКУ",
}


def _pre_row(label: str, value: str, width: int = 22) -> str:
    label = label.upper()
    space = width - len(label) - len(value)
    if space < 1:
        space = 1
    return f"{label}{' ' * space}{value}"


def _card_row(label: str, value: str, width: int = 18) -> str:
    space = width - len(label) - len(value)
    if space < 1:
        space = 1
    return f"{label}{' ' * space}{value}"


def format_tt_girls_block() -> str:
    try:
        girls = db.get_tt_girls()
    except Exception:
        girls = list(TT_GIRLS)
    if not girls:
        girls = list(TT_GIRLS)
    lines = []
    for g in girls:
        mark = g.get("mark") or "✦"
        name = g.get("name") or "—"
        lines.append(f"{mark} <b>{name}</b>")
        lines.append(f"   {font_num(int(g.get('videos') or 0))} видео · {font_num(int(g.get('photos') or 0))} фото")
    return "\n".join(lines)


def format_tariff_card(name: str, price: int, videos: int, photos: int, key: str = "") -> str:
    title = TARIFF_PLAIN.get(key) or (name or "").upper()
    if key == BUNDLE_KEY:
        tariff = db.get_tariff(key) or {}
        usd = tariff.get("price_usd") or 11
        stars = tariff.get("price_stars") or 790
        return (
            f"{tg_e('box')} <b>ВСЕ СРАЗУ</b>\n"
            f"─────────────\n"
            f"{_card_row('каналы', '6')}\n"
            f"{_card_row('было', font_num(BUNDLE_OLD_PRICE) + '₽')}\n"
            f"{_card_row('сейчас', font_num(price) + '₽')}\n"
            f"{_card_row('crypto', '$' + str(usd).rstrip('0').rstrip('.'))}\n"
            f"{_card_row('stars', str(int(stars)))}"
        )
    if key == TT_KEY:
        block = format_tt_girls_block()
        return (
            f"{tg_e('heart')} <b>ТТ ДЕВУШКУ</b>\n"
            f"─────────────\n"
            f"{block}\n"
            f"─────────────\n"
            f"{_card_row('итого', font_num(videos) + ' вид · ' + font_num(photos) + ' фото')}\n"
            f"{_card_row('цена', font_num(price) + '₽')}"
        )
    return (
        f"{tg_e('box')} <b>{title}</b>\n"
        f"─────────────\n"
        f"{_card_row('видео', font_num(videos))}\n"
        f"{_card_row('фото', font_num(photos))}\n"
        f"{_card_row('цена', font_num(price) + '₽')}"
    )


def format_tariffs_catalog(user_id: int, promo_applied: Optional[dict] = None) -> str:
    tariffs = db.get_tariffs()
    user_tariffs = db.get_user_tariffs(user_id)
    lines = [f"{tg_e('box')} <b>Выберите тариф</b>", ""]
    tariffs = sorted(tariffs, key=_tariff_sort_key)
    for t in tariffs:
        price = t["price"]
        if promo_applied:
            price = int(price * (100 - promo_applied["discount_percent"]) / 100)
        videos, photos = get_tariff_content(t)
        bought = t["key"] in user_tariffs
        mark = " +" if bought else ""
        if t["key"] == BUNDLE_KEY:
            lines.append(f"{t['name']}{mark}")
            lines.append(f"6 каналов   <s>{BUNDLE_OLD_PRICE}₽</s>   <b>{price}₽</b>")
            lines.append("")
            continue
        if t["key"] == TT_KEY:
            continue
        lines.append(f"{t['name']}{mark}")
        lines.append(f"📹 {_num(videos)}   📸 {_num(photos)}   💰 {price}₽")
        lines.append("")
    if promo_applied:
        lines.append(f"🏷 Промокод <b>{promo_applied['code']}</b> · −{promo_applied['discount_percent']}%")
    else:
        lines.append("<i>уже куплено — можно взять новую ссылку</i>")
    return "\n".join(lines).rstrip()


logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ==================== БАЗА ДАННЫХ ====================
class Database:
    def __init__(self, db_name: str = "bot.db"):
        self.conn = sqlite3.connect(db_name, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.cursor = self.conn.cursor()
        self._migrate()
        self._migrate_partners()
        self._migrate_referrals()

    def _column_exists(self, table: str, column: str) -> bool:
        self.cursor.execute(f"PRAGMA table_info({table})")
        return any(row["name"] == column for row in self.cursor.fetchall())

    def _migrate(self):
        self.cursor.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                paid INTEGER DEFAULT 0,
                link_used INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        if not self._column_exists("users", "tariff_key"):
            self.cursor.execute("ALTER TABLE users ADD COLUMN tariff_key TEXT")
            self.conn.commit()

        self.cursor.executescript("""
            CREATE TABLE IF NOT EXISTS link_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                link TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                expires_at TIMESTAMP,
                tariff_key TEXT
            );
        """)
        if not self._column_exists("link_history", "tariff_key"):
            try:
                self.cursor.execute("ALTER TABLE link_history ADD COLUMN tariff_key TEXT")
                self.conn.commit()
            except Exception:
                pass

        self.cursor.executescript("""
            CREATE TABLE IF NOT EXISTS broadcast_state (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                enabled INTEGER DEFAULT 1
            );
        """)
        self.cursor.execute("INSERT OR IGNORE INTO broadcast_state (id, enabled) VALUES (1, 1)")
        self.conn.commit()

        self.cursor.executescript("""
            CREATE TABLE IF NOT EXISTS manual_payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                photo_file_id TEXT,
                status TEXT DEFAULT 'PENDING',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                reviewed_at TIMESTAMP,
                reviewed_by INTEGER,
                tariff_key TEXT,
                promo_code TEXT,
                discounted_price INTEGER,
                payment_method TEXT DEFAULT 'card',
                crypto_amount REAL,
                stars_amount INTEGER,
                invoice_id TEXT
            );
        """)
        for col, typ in [
            ("payment_method", "TEXT DEFAULT 'card'"),
            ("crypto_amount", "REAL"),
            ("stars_amount", "INTEGER"),
            ("invoice_id", "TEXT"),
        ]:
            if not self._column_exists("manual_payments", col):
                try:
                    self.cursor.execute(f"ALTER TABLE manual_payments ADD COLUMN {col} {typ}")
                    self.conn.commit()
                except Exception:
                    pass

        self.cursor.executescript("""
            CREATE TABLE IF NOT EXISTS platega_invoices (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                tariff_key TEXT,
                amount REAL,
                method TEXT,
                transaction_id TEXT UNIQUE,
                pay_url TEXT,
                payment_id INTEGER,
                chat_id INTEGER,
                message_id INTEGER,
                status TEXT DEFAULT 'PENDING',
                created_at INTEGER,
                expires_at INTEGER
            );
        """)
        self.conn.commit()

        self.cursor.executescript("""
            CREATE TABLE IF NOT EXISTS tariffs (
                key TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                price INTEGER NOT NULL,
                price_usd REAL,
                price_stars INTEGER,
                videos INTEGER,
                photos INTEGER
            );
        """)
        if not self._column_exists("tariffs", "price_usd"):
            try:
                self.cursor.execute("ALTER TABLE tariffs ADD COLUMN price_usd REAL")
                self.conn.commit()
            except Exception:
                pass
        if not self._column_exists("tariffs", "price_stars"):
            try:
                self.cursor.execute("ALTER TABLE tariffs ADD COLUMN price_stars INTEGER")
                self.conn.commit()
            except Exception:
                pass
        if not self._column_exists("tariffs", "videos"):
            try:
                self.cursor.execute("ALTER TABLE tariffs ADD COLUMN videos INTEGER")
                self.conn.commit()
            except Exception:
                pass
        if not self._column_exists("tariffs", "photos"):
            try:
                self.cursor.execute("ALTER TABLE tariffs ADD COLUMN photos INTEGER")
                self.conn.commit()
            except Exception:
                pass

        defaults = [
            ("caucasus",   "Кавказ",   350, 3.4, 180, 4120, 820),
            ("russia",     "Подвал России",    199, 2.5, 190, 2870, 540),
            ("chechnya",   "Чечня",            250, 4.0, 300, 296, 185),
            ("ingushetia", "Ингушетия",        180, 3.0, 210, 1840, 360),
            ("dagestan",   "Дагестан",         199, 3.5, 290, 3010, 560),
            ("osetia",     "Грузия",  130, 3.2, 180, 1520, 290),
            ("all",        "Все сразу",     799, 11.0, 790, 13656, 2755),
            ("ttgirls",    "ТТ Девушку",    299, 4.0, 250, 100, 57),
        ]
        valid_keys = {d[0] for d in defaults}
        placeholders = ",".join("?" * len(valid_keys))
        self.cursor.execute(f"DELETE FROM tariffs WHERE key NOT IN ({placeholders})", tuple(valid_keys))
        for key, name, price_rub, price_usd, price_stars, videos, photos in defaults:
            self.cursor.execute(
                "INSERT INTO tariffs (key, name, price, price_usd, price_stars, videos, photos) "
                "VALUES (?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET name=excluded.name, "
                "videos=excluded.videos, photos=excluded.photos",
                (key, name, price_rub, price_usd, price_stars, videos, photos)
            )
        self.conn.commit()

        self.cursor.executescript("""
            CREATE TABLE IF NOT EXISTS bot_settings (
                key TEXT PRIMARY KEY,
                value TEXT
            );
            CREATE TABLE IF NOT EXISTS tt_girls (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                videos INTEGER DEFAULT 0,
                photos INTEGER DEFAULT 0,
                mark TEXT DEFAULT '✦',
                sort_order INTEGER DEFAULT 0,
                description TEXT DEFAULT ''
            );
        """)
        if not self._column_exists("tt_girls", "description"):
            try:
                self.cursor.execute("ALTER TABLE tt_girls ADD COLUMN description TEXT DEFAULT ''")
                self.conn.commit()
            except Exception:
                pass
        self.cursor.execute("SELECT COUNT(*) FROM tt_girls")
        if int(self.cursor.fetchone()[0]) == 0:
            for i, girl in enumerate(TT_GIRLS):
                self.cursor.execute(
                    "INSERT INTO tt_girls (name, videos, photos, mark, sort_order, description) VALUES (?, ?, ?, ?, ?, ?)",
                    (girl["name"], girl["videos"], girl["photos"], girl.get("mark") or "✦", i, girl.get("description") or "")
                )
            self.conn.commit()
        self._sync_tt_tariff_content()
        self.cursor.execute(
            "INSERT OR IGNORE INTO bot_settings (key, value) VALUES ('card_number', ?)",
            (CARD_NUMBER,)
        )
        self.cursor.execute(
            "INSERT OR IGNORE INTO bot_settings (key, value) VALUES ('card_number_tt', ?)",
            (CARD_NUMBER_TT,)
        )
        tt_intro = (
            "Короткий сборник с ТТ. Выбери девушку — внутри видео и фото.\n"
            "После оплаты придёт одноразовая ссылка в приват."
        )
        self.cursor.execute(
            "INSERT OR IGNORE INTO bot_settings (key, value) VALUES ('tt_section_text', ?)",
            (tt_intro,),
        )
        self.conn.commit()

        self.cursor.executescript("""
            CREATE TABLE IF NOT EXISTS user_tariffs (
                user_id INTEGER,
                tariff_key TEXT,
                PRIMARY KEY (user_id, tariff_key)
            );
        """)
        self.cursor.execute("""
            INSERT OR IGNORE INTO user_tariffs (user_id, tariff_key)
            SELECT user_id, COALESCE(tariff_key, 'caucasus') FROM users WHERE paid = 1
        """)
        self.conn.commit()

        self.cursor.executescript("""
            CREATE TABLE IF NOT EXISTS promo_codes (
                code TEXT PRIMARY KEY,
                discount_percent INTEGER NOT NULL,
                max_uses INTEGER NOT NULL,
                used INTEGER DEFAULT 0,
                is_active INTEGER DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS promo_usage (
                user_id INTEGER,
                promo_code TEXT,
                used_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (user_id, promo_code)
            );
        """)

        self.cursor.executescript("""
            CREATE TABLE IF NOT EXISTS reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                username TEXT,
                text TEXT,
                photo_file_id TEXT,
                is_anonymous INTEGER DEFAULT 1,
                from_chat_id INTEGER,
                message_id INTEGER,
                status TEXT DEFAULT 'PENDING',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                reviewed_at TIMESTAMP,
                reviewed_by INTEGER
            );
        """)

        # Таблица для автоматических Stars-платежей
        self.cursor.executescript("""
            CREATE TABLE IF NOT EXISTS star_payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                tariff_key TEXT NOT NULL,
                unique_stars INTEGER NOT NULL,
                amount_rub REAL DEFAULT 0,
                status TEXT DEFAULT 'PENDING',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                expires_at TIMESTAMP NOT NULL,
                paid_at TIMESTAMP
            );
        """)

        # Старые подарочные заявки остаются в БД, но не подходят под новый протокол.
        for col, kind in (
            ("recipient", "TEXT"),
            ("opened_ts", "INTEGER"),
            ("deadline_ts", "INTEGER"),
            ("provider_purchase_id", "TEXT"),
            ("provider_transaction_id", "TEXT"),
        ):
            if not self._column_exists("star_payments", col):
                self.cursor.execute(f"ALTER TABLE star_payments ADD COLUMN {col} {kind}")
        self.cursor.executescript("""
            CREATE UNIQUE INDEX IF NOT EXISTS uq_stars_provider_purchase
                ON star_payments(provider_purchase_id);
            CREATE UNIQUE INDEX IF NOT EXISTS uq_stars_provider_transaction
                ON star_payments(provider_transaction_id);
            CREATE INDEX IF NOT EXISTS idx_stars_notice_match
                ON star_payments(user_id, unique_stars, recipient, status, opened_ts, deadline_ts);
        """)

        self.cursor.executescript("""
            CREATE TABLE IF NOT EXISTS review_schedule (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                enabled INTEGER DEFAULT 0,
                interval_hours INTEGER DEFAULT 24,
                last_posted_at TEXT
            );
            CREATE TABLE IF NOT EXISTS scheduled_reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                text TEXT,
                photo_file_id TEXT,
                status TEXT DEFAULT 'QUEUED',
                scheduled_at TEXT NOT NULL,
                posted_at TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                created_by INTEGER
            );
        """)
        self.cursor.execute(
            "INSERT OR IGNORE INTO review_schedule (id, enabled, interval_hours) VALUES (1, 0, 24)"
        )
        self.cursor.executescript("""
            CREATE TABLE IF NOT EXISTS invite_links (
                invite_link TEXT PRIMARY KEY,
                chat_id INTEGER NOT NULL,
                tariff_key TEXT,
                created_by INTEGER,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                used INTEGER DEFAULT 0,
                used_by INTEGER,
                revoked INTEGER DEFAULT 0,
                intended_user_id INTEGER
            );
        """)
        if not self._column_exists("invite_links", "intended_user_id"):
            try:
                self.cursor.execute("ALTER TABLE invite_links ADD COLUMN intended_user_id INTEGER")
                self.conn.commit()
            except Exception:
                pass
        self.conn.commit()

    # ---------- Users ----------
    def add_user(self, user_id: int, username: str):
        self.cursor.execute(
            "INSERT OR IGNORE INTO users (user_id, username) VALUES (?, ?)",
            (user_id, username)
        )
        self.conn.commit()

    def has_tariff(self, user_id: int, tariff_key: str) -> bool:
        self.cursor.execute(
            "SELECT 1 FROM user_tariffs WHERE user_id = ? AND tariff_key = ?",
            (user_id, tariff_key)
        )
        return self.cursor.fetchone() is not None

    def has_any_tariff(self, user_id: int) -> bool:
        self.cursor.execute(
            "SELECT 1 FROM user_tariffs WHERE user_id = ? LIMIT 1",
            (user_id,)
        )
        return self.cursor.fetchone() is not None

    def add_tariff(self, user_id: int, tariff_key: str):
        self.cursor.execute(
            "INSERT OR IGNORE INTO user_tariffs (user_id, tariff_key) VALUES (?, ?)",
            (user_id, tariff_key)
        )
        self.conn.commit()

    def grant_purchase(self, user_id: int, tariff_key: str):
        keys = BUNDLE_KEYS if tariff_key == BUNDLE_KEY else [tariff_key]
        if tariff_key == BUNDLE_KEY:
            self.add_tariff(user_id, BUNDLE_KEY)
        for key in keys:
            self.add_tariff(user_id, key)
            self.delete_link_history(user_id, key)

    def get_user_tariffs(self, user_id: int) -> list[str]:
        self.cursor.execute(
            "SELECT tariff_key FROM user_tariffs WHERE user_id = ?",
            (user_id,)
        )
        return [row[0] for row in self.cursor.fetchall()]

    # ---------- Links ----------
    def add_link_history(self, user_id: int, tariff_key: str, link: str, expires_at: datetime):
        self.cursor.execute(
            "INSERT INTO link_history (user_id, tariff_key, link, expires_at) VALUES (?, ?, ?, ?)",
            (user_id, tariff_key, link, expires_at)
        )
        self.conn.commit()

    def is_link_used_for_tariff(self, user_id: int, tariff_key: str) -> bool:
        self.cursor.execute(
            "SELECT 1 FROM link_history WHERE user_id = ? AND tariff_key = ?",
            (user_id, tariff_key)
        )
        return self.cursor.fetchone() is not None

    def delete_link_history(self, user_id: int, tariff_key: str):
        self.cursor.execute(
            "DELETE FROM link_history WHERE user_id = ? AND tariff_key = ?",
            (user_id, tariff_key)
        )
        self.conn.commit()

    def get_last_link_time(self, user_id: int) -> Optional[datetime]:
        self.cursor.execute(
            "SELECT created_at FROM link_history WHERE user_id = ? ORDER BY created_at DESC LIMIT 1",
            (user_id,)
        )
        row = self.cursor.fetchone()
        if row:
            return datetime.fromisoformat(row[0])
        return None

    # ---------- Broadcast ----------
    def is_broadcast_enabled(self) -> bool:
        self.cursor.execute("SELECT enabled FROM broadcast_state WHERE id = 1")
        row = self.cursor.fetchone()
        if not row:
            self.cursor.execute("INSERT INTO broadcast_state (id, enabled) VALUES (1, 1)")
            self.conn.commit()
            return True
        return row[0] == 1

    def toggle_broadcast(self, enabled: bool):
        self.cursor.execute(
            "INSERT INTO broadcast_state (id, enabled) VALUES (1, ?) ON CONFLICT(id) DO UPDATE SET enabled = ?",
            (int(enabled), int(enabled))
        )
        self.conn.commit()

    # ---------- Payments (card / crypto) ----------
    def add_manual_payment(self, user_id: int, tariff_key: str, photo_file_id: str = None,
                           promo_code: Optional[str] = None, discounted_price: Optional[int] = None,
                           payment_method: str = 'card', crypto_amount: Optional[float] = None,
                           stars_amount: Optional[int] = None, invoice_id: Optional[str] = None) -> int:
        self.cursor.execute(
            "INSERT INTO manual_payments (user_id, tariff_key, photo_file_id, status, promo_code, "
            "discounted_price, payment_method, crypto_amount, stars_amount, invoice_id) "
            "VALUES (?, ?, ?, 'PENDING', ?, ?, ?, ?, ?, ?)",
            (user_id, tariff_key, photo_file_id, promo_code, discounted_price,
             payment_method, crypto_amount, stars_amount, invoice_id)
        )
        self.conn.commit()
        return self.cursor.lastrowid

    def get_pending_payment_by_user(self, user_id: int) -> Optional[dict]:
        self.cursor.execute(
            "SELECT * FROM manual_payments WHERE user_id = ? AND status = 'PENDING' ORDER BY id DESC LIMIT 1",
            (user_id,)
        )
        row = self.cursor.fetchone()
        return dict(row) if row else None

    def has_pending_payment(self, user_id: int) -> bool:
        return self.get_pending_payment_by_user(user_id) is not None

    def approve_payment(self, payment_id: int, admin_id: int):
        payment = self.get_payment_by_id(payment_id)
        if payment and payment.get("promo_code"):
            self.cursor.execute(
                "UPDATE promo_codes SET used = used + 1 WHERE code = ?",
                (payment["promo_code"],)
            )
            self.cursor.execute(
                "INSERT OR IGNORE INTO promo_usage (user_id, promo_code) VALUES (?, ?)",
                (payment["user_id"], payment["promo_code"])
            )
            self.conn.commit()
        self.cursor.execute(
            "UPDATE manual_payments SET status = 'APPROVED', reviewed_at = ?, reviewed_by = ? WHERE id = ?",
            (datetime.now().isoformat(), admin_id, payment_id)
        )
        self.conn.commit()

    def reject_payment(self, payment_id: int, admin_id: int):
        self.cursor.execute(
            "UPDATE manual_payments SET status = 'REJECTED', reviewed_at = ?, reviewed_by = ? WHERE id = ?",
            (datetime.now().isoformat(), admin_id, payment_id)
        )
        self.conn.commit()

    def get_payment_by_id(self, payment_id: int) -> Optional[dict]:
        self.cursor.execute("SELECT * FROM manual_payments WHERE id = ?", (payment_id,))
        row = self.cursor.fetchone()
        return dict(row) if row else None

    def get_pending_crypto_payments(self) -> list[dict]:
        self.cursor.execute(
            "SELECT * FROM manual_payments WHERE status = 'PENDING' AND payment_method = 'crypto' AND invoice_id IS NOT NULL"
        )
        return [dict(row) for row in self.cursor.fetchall()]

    def mark_payment_approved_by_invoice(self, invoice_id: str, admin_id: int = 0):
        self.cursor.execute(
            "UPDATE manual_payments SET status = 'APPROVED', reviewed_at = ?, reviewed_by = ? "
            "WHERE invoice_id = ? AND status = 'PENDING'",
            (datetime.now().isoformat(), admin_id, invoice_id)
        )
        self.conn.commit()

    # ---------- Platega (Картой | СБП) ----------
    def create_platega_invoice(self, user_id: int, tariff_key: str, amount: float, method: str,
                               transaction_id: str, pay_url: str, payment_id: int,
                               chat_id: int, message_id: int, created_at: int, expires_at: int) -> int:
        self.cursor.execute(
            "INSERT INTO platega_invoices (user_id, tariff_key, amount, method, transaction_id, pay_url, "
            "payment_id, chat_id, message_id, status, created_at, expires_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'PENDING', ?, ?)",
            (user_id, tariff_key, amount, method, transaction_id, pay_url, payment_id,
             chat_id, message_id, created_at, expires_at)
        )
        self.conn.commit()
        return self.cursor.lastrowid

    def get_platega_invoice(self, invoice_row_id: int) -> Optional[dict]:
        self.cursor.execute("SELECT * FROM platega_invoices WHERE id = ?", (invoice_row_id,))
        row = self.cursor.fetchone()
        return dict(row) if row else None

    def get_active_platega_invoice(self, user_id: int, now: int) -> Optional[dict]:
        self.cursor.execute(
            "SELECT * FROM platega_invoices WHERE user_id = ? AND status = 'PENDING' AND expires_at > ? "
            "ORDER BY id DESC LIMIT 1",
            (user_id, now)
        )
        row = self.cursor.fetchone()
        return dict(row) if row else None

    def get_platega_recent_created(self, user_id: int, since: int) -> list[int]:
        self.cursor.execute(
            "SELECT created_at FROM platega_invoices WHERE user_id = ? AND created_at > ? ORDER BY created_at ASC",
            (user_id, since)
        )
        return [r[0] for r in self.cursor.fetchall()]

    def get_platega_to_check(self, now: int) -> list[dict]:
        self.cursor.execute(
            "SELECT * FROM platega_invoices WHERE status = 'PENDING' "
            "OR (status IN ('EXPIRED', 'CANCELLED') AND created_at > ?)",
            (now - PLATEGA_LATE_GRACE_SECONDS,)
        )
        return [dict(r) for r in self.cursor.fetchall()]

    def set_platega_status(self, invoice_row_id: int, status: str):
        self.cursor.execute("UPDATE platega_invoices SET status = ? WHERE id = ?", (status, invoice_row_id))
        self.conn.commit()

    def set_manual_payment_status(self, payment_id: Optional[int], status: str, only_pending: bool = True):
        if not payment_id:
            return
        sql = "UPDATE manual_payments SET status = ?, reviewed_at = ?, reviewed_by = 0 WHERE id = ?"
        if only_pending:
            sql += " AND status = 'PENDING'"
        self.cursor.execute(sql, (status, datetime.now().isoformat(), payment_id))
        self.conn.commit()

    # ---------- Star payments (auto) ----------
    def create_star_payment(self, user_id: int, tariff_key: str, stars: int, recipient: str,
                            amount_rub: float = 0) -> dict:
        now = int(time.time())
        deadline = now + STAR_PAYMENT_TTL_SECONDS
        with self.conn:
            self.cursor.execute("BEGIN IMMEDIATE")
            self.cursor.execute(
                "SELECT * FROM star_payments WHERE user_id = ? AND status = 'PENDING' "
                "AND recipient IS NOT NULL AND deadline_ts > ? ORDER BY id DESC LIMIT 1",
                (user_id, now),
            )
            row = self.cursor.fetchone()
            if row:
                return dict(row)
            self.cursor.execute(
                "INSERT INTO star_payments (user_id, tariff_key, unique_stars, amount_rub, status, "
                "expires_at, recipient, opened_ts, deadline_ts) VALUES (?, ?, ?, ?, 'PENDING', ?, ?, ?, ?)",
                (user_id, tariff_key, stars, float(amount_rub or 0),
                 datetime.fromtimestamp(deadline).isoformat(), recipient, now, deadline),
            )
            payment_id = self.cursor.lastrowid
            self.cursor.execute("SELECT * FROM star_payments WHERE id = ?", (payment_id,))
            return dict(self.cursor.fetchone())

    def claim_star_purchase(self, receipt: dict, received_ts: int) -> Optional[dict]:
        """Атомарная привязка чека и выдача доступа; один чек — один заказ."""
        with self.conn:
            self.cursor.execute("BEGIN IMMEDIATE")
            self.cursor.execute(
                "SELECT 1 FROM star_payments WHERE provider_purchase_id = ? OR provider_transaction_id = ?",
                (receipt["purchase_id"], receipt["transaction_id"]),
            )
            if self.cursor.fetchone():
                return None
            self.cursor.execute(
                "SELECT * FROM star_payments WHERE user_id = ? AND unique_stars = ? "
                "AND recipient = ? AND status = 'PENDING' AND opened_ts <= ? AND deadline_ts > ? "
                "ORDER BY id DESC LIMIT 1",
                (receipt["user_id"], receipt["stars"], receipt["recipient"], received_ts, received_ts),
            )
            row = self.cursor.fetchone()
            if not row:
                return None
            payment = dict(row)
            self.cursor.execute(
                "UPDATE star_payments SET status = 'PAID', paid_at = ?, provider_purchase_id = ?, "
                "provider_transaction_id = ? WHERE id = ? AND status = 'PENDING'",
                (datetime.now().isoformat(), receipt["purchase_id"], receipt["transaction_id"], payment["id"]),
            )
            if self.cursor.rowcount != 1:
                return None
            tariff_key = payment["tariff_key"]
            keys = [BUNDLE_KEY, *BUNDLE_KEYS] if tariff_key == BUNDLE_KEY else [tariff_key]
            for key in keys:
                self.cursor.execute(
                    "INSERT OR IGNORE INTO user_tariffs (user_id, tariff_key) VALUES (?, ?)",
                    (payment["user_id"], key),
                )
                if key != BUNDLE_KEY:
                    self.cursor.execute(
                        "DELETE FROM link_history WHERE user_id = ? AND tariff_key = ?",
                        (payment["user_id"], key),
                    )
            return payment

    # ---------- Reviews ----------
    def add_review(self, user_id: int, username: str, text: str, is_anonymous: bool,
                   photo_file_id: Optional[str] = None,
                   from_chat_id: Optional[int] = None, message_id: Optional[int] = None) -> int:
        self.cursor.execute(
            "INSERT INTO reviews (user_id, username, text, photo_file_id, is_anonymous, from_chat_id, message_id, status) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, 'PENDING')",
            (user_id, username, text, photo_file_id, 1 if is_anonymous else 0, from_chat_id, message_id)
        )
        self.conn.commit()
        return self.cursor.lastrowid

    def get_review(self, review_id: int) -> Optional[dict]:
        self.cursor.execute("SELECT * FROM reviews WHERE id = ?", (review_id,))
        row = self.cursor.fetchone()
        return dict(row) if row else None

    def has_pending_review(self, user_id: int) -> bool:
        return self.get_pending_review_by_user(user_id) is not None

    def get_pending_review_by_user(self, user_id: int) -> Optional[dict]:
        self.cursor.execute(
            "SELECT * FROM reviews WHERE user_id = ? AND status = 'PENDING' ORDER BY id DESC LIMIT 1",
            (user_id,)
        )
        row = self.cursor.fetchone()
        return dict(row) if row else None

    def approve_review(self, review_id: int, admin_id: int):
        self.cursor.execute(
            "UPDATE reviews SET status = 'APPROVED', reviewed_at = ?, reviewed_by = ? WHERE id = ?",
            (datetime.now().isoformat(), admin_id, review_id)
        )
        self.conn.commit()

    def reject_review(self, review_id: int, admin_id: int):
        self.cursor.execute(
            "UPDATE reviews SET status = 'REJECTED', reviewed_at = ?, reviewed_by = ? WHERE id = ?",
            (datetime.now().isoformat(), admin_id, review_id)
        )
        self.conn.commit()

    def get_approved_reviews(self, limit: int = 5) -> list[dict]:
        self.cursor.execute("""
            SELECT id, user_id, username, text, is_anonymous, created_at
            FROM reviews WHERE status = 'APPROVED'
            ORDER BY created_at DESC LIMIT ?
        """, (limit,))
        return [dict(row) for row in self.cursor.fetchall()]

    # ---------- Tariffs ----------
    def get_tariffs(self) -> list[dict]:
        self.cursor.execute("SELECT * FROM tariffs")
        return [dict(row) for row in self.cursor.fetchall()]

    def get_tariff(self, key: str) -> Optional[dict]:
        self.cursor.execute("SELECT * FROM tariffs WHERE key = ?", (key,))
        row = self.cursor.fetchone()
        return dict(row) if row else None

    def update_tariff_price(self, key: str, price: int):
        self.cursor.execute("UPDATE tariffs SET price = ? WHERE key = ?", (price, key))
        self.conn.commit()

    def update_tariff_field(self, key: str, field: str, value):
        if field not in ("price", "price_usd", "price_stars", "videos", "photos", "name"):
            raise ValueError(field)
        self.cursor.execute(f"UPDATE tariffs SET {field} = ? WHERE key = ?", (value, key))
        self.conn.commit()

    def get_setting(self, key: str, default: Optional[str] = None) -> Optional[str]:
        self.cursor.execute("SELECT value FROM bot_settings WHERE key = ?", (key,))
        row = self.cursor.fetchone()
        if not row or row[0] is None:
            return default
        return str(row[0])

    def set_setting(self, key: str, value: str):
        self.cursor.execute(
            "INSERT INTO bot_settings (key, value) VALUES (?, ?) "
            "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, str(value))
        )
        self.conn.commit()

    def get_tt_girls(self) -> list[dict]:
        self.cursor.execute(
            "SELECT * FROM tt_girls ORDER BY sort_order ASC, id ASC"
        )
        return [dict(row) for row in self.cursor.fetchall()]

    def get_tt_girl(self, girl_id: int) -> Optional[dict]:
        self.cursor.execute("SELECT * FROM tt_girls WHERE id = ?", (girl_id,))
        row = self.cursor.fetchone()
        return dict(row) if row else None

    def add_tt_girl(self, name: str, videos: int, photos: int, mark: str = "✦") -> int:
        self.cursor.execute("SELECT COALESCE(MAX(sort_order), -1) FROM tt_girls")
        nxt = int(self.cursor.fetchone()[0]) + 1
        marks = ["✦", "✧", "★", "♡", "❀", "☾"]
        if not mark:
            mark = marks[nxt % len(marks)]
        self.cursor.execute(
            "INSERT INTO tt_girls (name, videos, photos, mark, sort_order) VALUES (?, ?, ?, ?, ?)",
            (name, int(videos), int(photos), mark, nxt)
        )
        self.conn.commit()
        self._sync_tt_tariff_content()
        return self.cursor.lastrowid

    def delete_tt_girl(self, girl_id: int):
        self.cursor.execute("DELETE FROM tt_girls WHERE id = ?", (girl_id,))
        self.conn.commit()
        self._sync_tt_tariff_content()

    def update_tt_girl_description(self, girl_id: int, text: str):
        self.cursor.execute(
            "UPDATE tt_girls SET description = ? WHERE id = ?",
            (text, girl_id)
        )
        self.conn.commit()

    def update_tt_girl_counts(self, girl_id: int, videos: int, photos: int):
        self.cursor.execute(
            "UPDATE tt_girls SET videos = ?, photos = ? WHERE id = ?",
            (int(videos), int(photos), girl_id)
        )
        self.conn.commit()
        self._sync_tt_tariff_content()

    def update_tt_girl_name(self, girl_id: int, name: str):
        self.cursor.execute(
            "UPDATE tt_girls SET name = ? WHERE id = ?",
            (name, girl_id)
        )
        self.conn.commit()

    def tt_totals(self) -> tuple[int, int]:
        self.cursor.execute("SELECT COALESCE(SUM(videos), 0), COALESCE(SUM(photos), 0) FROM tt_girls")
        row = self.cursor.fetchone()
        return int(row[0] or 0), int(row[1] or 0)

    def _sync_tt_tariff_content(self):
        videos, photos = self.tt_totals()
        if videos or photos:
            self.cursor.execute(
                "UPDATE tariffs SET videos = ?, photos = ? WHERE key = ?",
                (videos, photos, TT_KEY)
            )
            self.conn.commit()

    def get_all_user_ids(self) -> list[int]:
        self.cursor.execute("SELECT user_id FROM users")
        return [row[0] for row in self.cursor.fetchall()]

    # ---------- Promo ----------
    def create_promo(self, code: str, discount_percent: int, max_uses: int):
        self.cursor.execute(
            "INSERT OR REPLACE INTO promo_codes (code, discount_percent, max_uses, used, is_active) VALUES (?, ?, ?, 0, 1)",
            (code, discount_percent, max_uses)
        )
        self.conn.commit()

    def get_promo(self, code: str) -> Optional[dict]:
        self.cursor.execute("SELECT * FROM promo_codes WHERE code = ?", (code,))
        row = self.cursor.fetchone()
        return dict(row) if row else None

    def list_promos(self) -> list[dict]:
        self.cursor.execute("SELECT * FROM promo_codes ORDER BY code")
        return [dict(row) for row in self.cursor.fetchall()]

    def delete_promo(self, code: str):
        self.cursor.execute("DELETE FROM promo_codes WHERE code = ?", (code,))
        self.conn.commit()

    def is_promo_used_by_user(self, user_id: int, promo_code: str) -> bool:
        self.cursor.execute(
            "SELECT 1 FROM promo_usage WHERE user_id = ? AND promo_code = ?",
            (user_id, promo_code)
        )
        return self.cursor.fetchone() is not None

    def save_invite_link(
        self,
        invite_link: str,
        chat_id: int,
        tariff_key: str,
        created_by: int = 0,
        intended_user_id: Optional[int] = None,
    ):
        self.cursor.execute(
            "INSERT OR REPLACE INTO invite_links "
            "(invite_link, chat_id, tariff_key, created_by, used, revoked, intended_user_id) "
            "VALUES (?, ?, ?, ?, 0, 0, ?)",
            (invite_link, chat_id, tariff_key, created_by, intended_user_id)
        )
        self.conn.commit()

    def get_invite_by_link(self, invite_link: str) -> Optional[dict]:
        self.cursor.execute("SELECT * FROM invite_links WHERE invite_link = ?", (invite_link,))
        row = self.cursor.fetchone()
        return dict(row) if row else None

    def claim_invite(self, invite_link: str, used_by: int) -> bool:
        """Атомарно занимает одноразовый инвайт до одобрения входа."""
        self.cursor.execute(
            "UPDATE invite_links SET used = 1, used_by = ? "
            "WHERE invite_link = ? AND used = 0 AND revoked = 0 "
            "AND (intended_user_id IS NULL OR intended_user_id = ?)",
            (used_by, invite_link, used_by)
        )
        self.conn.commit()
        return self.cursor.rowcount == 1

    def mark_invite_used(self, invite_link: str, used_by: int):
        self.cursor.execute(
            "UPDATE invite_links SET used = 1, used_by = ?, revoked = 1 WHERE invite_link = ?",
            (used_by, invite_link)
        )
        self.conn.commit()

    def revoke_invite_record(self, invite_link: str):
        self.cursor.execute(
            "UPDATE invite_links SET revoked = 1 WHERE invite_link = ?",
            (invite_link,)
        )
        self.conn.commit()

    # ---------- Scheduled reviews ----------
    def get_review_schedule(self) -> dict:
        self.cursor.execute("SELECT * FROM review_schedule WHERE id = 1")
        row = self.cursor.fetchone()
        if not row:
            self.cursor.execute(
                "INSERT INTO review_schedule (id, enabled, interval_hours) VALUES (1, 0, 24)"
            )
            self.conn.commit()
            return {"id": 1, "enabled": 0, "interval_hours": 24, "last_posted_at": None}
        return dict(row)

    def set_review_schedule_enabled(self, enabled: bool):
        self.cursor.execute(
            "UPDATE review_schedule SET enabled = ? WHERE id = 1",
            (1 if enabled else 0,)
        )
        self.conn.commit()

    def set_review_interval_hours(self, hours: int):
        self.cursor.execute(
            "UPDATE review_schedule SET interval_hours = ? WHERE id = 1",
            (max(1, int(hours)),)
        )
        self.conn.commit()

    def set_review_last_posted(self, when: datetime):
        self.cursor.execute(
            "UPDATE review_schedule SET last_posted_at = ? WHERE id = 1",
            (when.isoformat(),)
        )
        self.conn.commit()

    def count_queued_reviews(self) -> int:
        self.cursor.execute(
            "SELECT COUNT(*) FROM scheduled_reviews WHERE status = 'QUEUED'"
        )
        return int(self.cursor.fetchone()[0])

    def get_queued_reviews(self, limit: int = 15) -> list[dict]:
        self.cursor.execute(
            "SELECT * FROM scheduled_reviews WHERE status = 'QUEUED' "
            "ORDER BY scheduled_at ASC, id ASC LIMIT ?",
            (limit,)
        )
        return [dict(row) for row in self.cursor.fetchall()]

    def get_next_queued_review(self) -> Optional[dict]:
        self.cursor.execute(
            "SELECT * FROM scheduled_reviews WHERE status = 'QUEUED' "
            "ORDER BY scheduled_at ASC, id ASC LIMIT 1"
        )
        row = self.cursor.fetchone()
        return dict(row) if row else None

    def get_due_scheduled_review(self) -> Optional[dict]:
        now = datetime.now().isoformat()
        self.cursor.execute(
            "SELECT * FROM scheduled_reviews WHERE status = 'QUEUED' AND scheduled_at <= ? "
            "ORDER BY scheduled_at ASC, id ASC LIMIT 1",
            (now,)
        )
        row = self.cursor.fetchone()
        return dict(row) if row else None

    def get_last_queued_at(self) -> Optional[datetime]:
        self.cursor.execute(
            "SELECT scheduled_at FROM scheduled_reviews WHERE status = 'QUEUED' "
            "ORDER BY scheduled_at DESC, id DESC LIMIT 1"
        )
        row = self.cursor.fetchone()
        if not row or not row[0]:
            return None
        try:
            return datetime.fromisoformat(row[0])
        except Exception:
            return None

    def add_scheduled_review(self, text: str, photo_file_id: Optional[str],
                             scheduled_at: datetime, created_by: int) -> int:
        self.cursor.execute(
            "INSERT INTO scheduled_reviews (text, photo_file_id, status, scheduled_at, created_by) "
            "VALUES (?, ?, 'QUEUED', ?, ?)",
            (text, photo_file_id, scheduled_at.isoformat(), created_by)
        )
        self.conn.commit()
        return self.cursor.lastrowid

    def mark_scheduled_review_posted(self, review_id: int):
        now = datetime.now().isoformat()
        self.cursor.execute(
            "UPDATE scheduled_reviews SET status = 'POSTED', posted_at = ? WHERE id = ?",
            (now, review_id)
        )
        self.cursor.execute(
            "UPDATE review_schedule SET last_posted_at = ? WHERE id = 1",
            (now,)
        )
        self.conn.commit()

    def delete_scheduled_review(self, review_id: int):
        self.cursor.execute("DELETE FROM scheduled_reviews WHERE id = ?", (review_id,))
        self.conn.commit()

    def clear_queued_reviews(self):
        self.cursor.execute("DELETE FROM scheduled_reviews WHERE status = 'QUEUED'")
        self.conn.commit()

    def get_scheduled_review(self, review_id: int) -> Optional[dict]:
        self.cursor.execute("SELECT * FROM scheduled_reviews WHERE id = ?", (review_id,))
        row = self.cursor.fetchone()
        return dict(row) if row else None

    def rebuild_queued_schedule(self, start_from: Optional[datetime] = None):
        settings = self.get_review_schedule()
        hours = max(1, int(settings.get("interval_hours") or 24))
        rows = self.get_queued_reviews(limit=1000)
        if not rows:
            return
        cursor_time = start_from or datetime.now() + timedelta(minutes=5)
        for row in rows:
            self.cursor.execute(
                "UPDATE scheduled_reviews SET scheduled_at = ? WHERE id = ?",
                (cursor_time.isoformat(), row["id"])
            )
            cursor_time = cursor_time + timedelta(hours=hours)
        self.conn.commit()


    def _migrate_partners(self):
        if not self._column_exists("users", "partner_id"):
            try:
                self.cursor.execute("ALTER TABLE users ADD COLUMN partner_id INTEGER")
                self.conn.commit()
            except Exception:
                pass
        if not self._column_exists("manual_payments", "partner_id"):
            try:
                self.cursor.execute("ALTER TABLE manual_payments ADD COLUMN partner_id INTEGER")
                self.conn.commit()
            except Exception:
                pass
        self.cursor.executescript("""
            CREATE TABLE IF NOT EXISTS partners (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                code TEXT NOT NULL UNIQUE,
                user_id INTEGER,
                card_number TEXT DEFAULT '',
                card_number_tt TEXT DEFAULT '',
                crypto_token TEXT DEFAULT '',
                stars_username TEXT DEFAULT '',
                stars_bot_url TEXT DEFAULT '',
                stars_session TEXT DEFAULT '',
                is_active INTEGER DEFAULT 1,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS partner_prices (
                partner_id INTEGER NOT NULL,
                tariff_key TEXT NOT NULL,
                price INTEGER,
                price_usd REAL,
                price_stars INTEGER,
                PRIMARY KEY (partner_id, tariff_key)
            );
        """)
        self.conn.commit()

    def _migrate_referrals(self):
        # Отдельные таблицы: не затрагивают старую систему партнёров и её partner_id.
        if not self._column_exists("star_payments", "amount_rub"):
            try:
                self.cursor.execute("ALTER TABLE star_payments ADD COLUMN amount_rub REAL DEFAULT 0")
                self.conn.commit()
            except Exception:
                pass
        # Используем отдельное имя таблицы: в старых базах уже может существовать
        # таблица referrals с другой структурой. CREATE TABLE IF NOT EXISTS не меняет
        # её схему, поэтому создание индекса по referrer_user_id могло ронять запуск.
        # Старую таблицу не изменяем и не удаляем.
        self.cursor.executescript("""
            CREATE TABLE IF NOT EXISTS affiliate_referrals (
                referred_user_id INTEGER PRIMARY KEY,
                referrer_user_id INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS idx_affiliate_referrals_referrer
                ON affiliate_referrals(referrer_user_id);

            CREATE TABLE IF NOT EXISTS affiliate_balances (
                user_id INTEGER PRIMARY KEY,
                available_rub REAL NOT NULL DEFAULT 0,
                reserved_rub REAL NOT NULL DEFAULT 0,
                paid_rub REAL NOT NULL DEFAULT 0,
                total_earned_rub REAL NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS affiliate_earnings (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                referrer_user_id INTEGER NOT NULL,
                buyer_user_id INTEGER NOT NULL,
                source_ref TEXT NOT NULL UNIQUE,
                tariff_key TEXT,
                purchase_rub REAL NOT NULL,
                commission_rub REAL NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS idx_affiliate_earnings_referrer ON affiliate_earnings(referrer_user_id);

            CREATE TABLE IF NOT EXISTS affiliate_withdrawals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                method TEXT NOT NULL,
                asset TEXT NOT NULL,
                network TEXT NOT NULL,
                destination TEXT NOT NULL,
                amount_rub REAL NOT NULL,
                payout_amount REAL NOT NULL,
                status TEXT NOT NULL DEFAULT 'PENDING',
                txid TEXT DEFAULT '',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                processed_at TIMESTAMP,
                processed_by INTEGER
            );
            CREATE INDEX IF NOT EXISTS idx_affiliate_withdrawals_status ON affiliate_withdrawals(status);
        """)
        # Если в старой БД уже была таблица referrals с совместимой схемой,
        # переносим её записи в новую таблицу. Несовместимую legacy-таблицу
        # оставляем нетронутой — это предотвращает потерю старых данных.
        self.cursor.execute("SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'referrals'")
        if self.cursor.fetchone():
            self.cursor.execute("PRAGMA table_info(referrals)")
            legacy_columns = {row["name"] for row in self.cursor.fetchall()}
            if {"referred_user_id", "referrer_user_id"}.issubset(legacy_columns):
                if "created_at" in legacy_columns:
                    self.cursor.execute("""
                        INSERT OR IGNORE INTO affiliate_referrals
                            (referred_user_id, referrer_user_id, created_at)
                        SELECT referred_user_id, referrer_user_id, created_at
                        FROM referrals
                        WHERE referred_user_id IS NOT NULL AND referrer_user_id IS NOT NULL
                    """)
                else:
                    self.cursor.execute("""
                        INSERT OR IGNORE INTO affiliate_referrals
                            (referred_user_id, referrer_user_id)
                        SELECT referred_user_id, referrer_user_id
                        FROM referrals
                        WHERE referred_user_id IS NOT NULL AND referrer_user_id IS NOT NULL
                    """)

        defaults = {
            "referral_commission_percent": "40",
            "referral_min_withdraw_rub": "500",
            # Курсы задаются администратором; 0 означает, что способ пока выключен.
            "referral_rub_per_star": "0",
            "referral_rub_per_usdt": "0",
            "referral_rub_per_ton": "0",
        }
        for key, value in defaults.items():
            self.cursor.execute(
                "INSERT OR IGNORE INTO bot_settings (key, value) VALUES (?, ?)",
                (key, value)
            )
        self.conn.commit()

    def bind_referral(self, referrer_user_id: int, referred_user_id: int) -> bool:
        referrer_user_id = int(referrer_user_id)
        referred_user_id = int(referred_user_id)
        if referrer_user_id <= 0 or referred_user_id <= 0 or referrer_user_id == referred_user_id:
            return False
        self.cursor.execute("SELECT 1 FROM users WHERE user_id = ?", (referrer_user_id,))
        if not self.cursor.fetchone():
            return False
        if self.has_any_tariff(referred_user_id):
            return False
        # Нельзя привязать пригласившего задним числом после создания активного/успешного заказа.
        self.cursor.execute(
            "SELECT 1 FROM manual_payments WHERE user_id = ? AND status IN ('PENDING', 'APPROVED') LIMIT 1",
            (referred_user_id,)
        )
        if self.cursor.fetchone():
            return False
        self.cursor.execute(
            "SELECT 1 FROM star_payments WHERE user_id = ? AND status IN ('PENDING', 'PAID') LIMIT 1",
            (referred_user_id,)
        )
        if self.cursor.fetchone():
            return False
        self.cursor.execute(
            "INSERT OR IGNORE INTO affiliate_referrals (referred_user_id, referrer_user_id) VALUES (?, ?)",
            (referred_user_id, referrer_user_id)
        )
        self.conn.commit()
        return self.cursor.rowcount == 1

    def get_referrer_for_user(self, user_id: int) -> Optional[int]:
        self.cursor.execute(
            "SELECT referrer_user_id FROM affiliate_referrals WHERE referred_user_id = ?",
            (int(user_id),)
        )
        row = self.cursor.fetchone()
        return int(row[0]) if row else None

    def get_affiliate_balance(self, user_id: int) -> dict:
        self.cursor.execute("INSERT OR IGNORE INTO affiliate_balances (user_id) VALUES (?)", (int(user_id),))
        self.conn.commit()
        self.cursor.execute("SELECT * FROM affiliate_balances WHERE user_id = ?", (int(user_id),))
        row = self.cursor.fetchone()
        return dict(row) if row else {
            "user_id": int(user_id), "available_rub": 0.0, "reserved_rub": 0.0,
            "paid_rub": 0.0, "total_earned_rub": 0.0
        }

    def get_referral_stats(self, user_id: int) -> dict:
        self.cursor.execute("SELECT COUNT(*) FROM affiliate_referrals WHERE referrer_user_id = ?", (int(user_id),))
        invited = int(self.cursor.fetchone()[0] or 0)
        self.cursor.execute(
            "SELECT COUNT(DISTINCT buyer_user_id), COALESCE(SUM(commission_rub), 0) "
            "FROM affiliate_earnings WHERE referrer_user_id = ?",
            (int(user_id),)
        )
        row = self.cursor.fetchone()
        balance = self.get_affiliate_balance(user_id)
        return {
            "invited": invited,
            "buyers": int(row[0] or 0),
            "earned_from_sales": float(row[1] or 0),
            **balance,
        }

    def credit_referral_commission(self, buyer_user_id: int, source_ref: str, tariff_key: str, purchase_rub: float, percent: float = 40.0) -> Optional[dict]:
        buyer_user_id = int(buyer_user_id)
        referrer_user_id = self.get_referrer_for_user(buyer_user_id)
        purchase_rub = round(max(0.0, float(purchase_rub or 0)), 2)
        commission_rub = round(purchase_rub * float(percent) / 100.0, 2)
        if not referrer_user_id or purchase_rub <= 0 or commission_rub <= 0 or not source_ref:
            return None
        self.cursor.execute(
            "INSERT OR IGNORE INTO affiliate_earnings "
            "(referrer_user_id, buyer_user_id, source_ref, tariff_key, purchase_rub, commission_rub) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (referrer_user_id, buyer_user_id, str(source_ref), tariff_key, purchase_rub, commission_rub)
        )
        if self.cursor.rowcount != 1:
            self.conn.commit()
            return None
        self.cursor.execute("INSERT OR IGNORE INTO affiliate_balances (user_id) VALUES (?)", (referrer_user_id,))
        self.cursor.execute(
            "UPDATE affiliate_balances SET available_rub = available_rub + ?, "
            "total_earned_rub = total_earned_rub + ? WHERE user_id = ?",
            (commission_rub, commission_rub, referrer_user_id)
        )
        self.conn.commit()
        balance = self.get_affiliate_balance(referrer_user_id)
        return {
            "referrer_user_id": referrer_user_id, "buyer_user_id": buyer_user_id,
            "purchase_rub": purchase_rub, "commission_rub": commission_rub,
            "available_rub": float(balance.get("available_rub") or 0),
        }

    def get_user_referral_earnings(self, user_id: int, limit: int = 10) -> list[dict]:
        self.cursor.execute(
            "SELECT * FROM affiliate_earnings WHERE referrer_user_id = ? ORDER BY id DESC LIMIT ?",
            (int(user_id), int(limit))
        )
        return [dict(row) for row in self.cursor.fetchall()]

    def create_withdrawal_request(self, user_id: int, method: str, asset: str, network: str, destination: str, amount_rub: float, payout_amount: float) -> Optional[dict]:
        amount_rub = round(float(amount_rub), 2)
        payout_amount = float(payout_amount)
        if amount_rub <= 0 or payout_amount <= 0:
            return None
        try:
            self.conn.execute("BEGIN IMMEDIATE")
            row = self.conn.execute(
                "SELECT available_rub FROM affiliate_balances WHERE user_id = ?", (int(user_id),)
            ).fetchone()
            available = float(row[0] or 0) if row else 0.0
            if available + 0.000001 < amount_rub:
                self.conn.rollback()
                return None
            cur = self.conn.execute(
                "INSERT INTO affiliate_withdrawals "
                "(user_id, method, asset, network, destination, amount_rub, payout_amount, status) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, 'PENDING')",
                (int(user_id), method, asset, network, destination, amount_rub, payout_amount)
            )
            request_id = int(cur.lastrowid)
            self.conn.execute(
                "UPDATE affiliate_balances SET available_rub = available_rub - ?, "
                "reserved_rub = reserved_rub + ? WHERE user_id = ?",
                (amount_rub, amount_rub, int(user_id))
            )
            self.conn.commit()
            return self.get_withdrawal_request(request_id)
        except Exception:
            self.conn.rollback()
            raise

    def get_withdrawal_request(self, request_id: int) -> Optional[dict]:
        self.cursor.execute("SELECT * FROM affiliate_withdrawals WHERE id = ?", (int(request_id),))
        row = self.cursor.fetchone()
        return dict(row) if row else None

    def list_withdrawal_requests(self, status: Optional[str] = None, limit: int = 30) -> list[dict]:
        if status:
            self.cursor.execute(
                "SELECT * FROM affiliate_withdrawals WHERE status = ? ORDER BY id DESC LIMIT ?",
                (status, int(limit))
            )
        else:
            self.cursor.execute("SELECT * FROM affiliate_withdrawals ORDER BY id DESC LIMIT ?", (int(limit),))
        return [dict(row) for row in self.cursor.fetchall()]

    def get_user_withdrawal_requests(self, user_id: int, limit: int = 10) -> list[dict]:
        self.cursor.execute(
            "SELECT * FROM affiliate_withdrawals WHERE user_id = ? ORDER BY id DESC LIMIT ?",
            (int(user_id), int(limit))
        )
        return [dict(row) for row in self.cursor.fetchall()]

    def complete_withdrawal_request(self, request_id: int, admin_id: int, txid: str = "") -> Optional[dict]:
        try:
            self.conn.execute("BEGIN IMMEDIATE")
            row = self.conn.execute(
                "SELECT * FROM affiliate_withdrawals WHERE id = ?", (int(request_id),)
            ).fetchone()
            if not row or row["status"] != "PENDING":
                self.conn.rollback()
                return None
            amount = float(row["amount_rub"] or 0)
            self.conn.execute(
                "UPDATE affiliate_balances SET reserved_rub = MAX(0, reserved_rub - ?), "
                "paid_rub = paid_rub + ? WHERE user_id = ?",
                (amount, amount, int(row["user_id"]))
            )
            self.conn.execute(
                "UPDATE affiliate_withdrawals SET status = 'PAID', txid = ?, processed_at = ?, processed_by = ? "
                "WHERE id = ? AND status = 'PENDING'",
                (txid or "", datetime.now().isoformat(), int(admin_id), int(request_id))
            )
            self.conn.commit()
            return self.get_withdrawal_request(request_id)
        except Exception:
            self.conn.rollback()
            raise

    def reject_withdrawal_request(self, request_id: int, admin_id: int) -> Optional[dict]:
        try:
            self.conn.execute("BEGIN IMMEDIATE")
            row = self.conn.execute(
                "SELECT * FROM affiliate_withdrawals WHERE id = ?", (int(request_id),)
            ).fetchone()
            if not row or row["status"] != "PENDING":
                self.conn.rollback()
                return None
            amount = float(row["amount_rub"] or 0)
            self.conn.execute(
                "UPDATE affiliate_balances SET reserved_rub = MAX(0, reserved_rub - ?), "
                "available_rub = available_rub + ? WHERE user_id = ?",
                (amount, amount, int(row["user_id"]))
            )
            self.conn.execute(
                "UPDATE affiliate_withdrawals SET status = 'REJECTED', processed_at = ?, processed_by = ? "
                "WHERE id = ? AND status = 'PENDING'",
                (datetime.now().isoformat(), int(admin_id), int(request_id))
            )
            self.conn.commit()
            return self.get_withdrawal_request(request_id)
        except Exception:
            self.conn.rollback()
            raise

    def count_pending_withdrawals(self) -> int:
        self.cursor.execute("SELECT COUNT(*) FROM affiliate_withdrawals WHERE status = 'PENDING'")
        return int(self.cursor.fetchone()[0] or 0)

    def create_partner(self, name: str, code: str, user_id: Optional[int] = None) -> int:
        self.cursor.execute(
            "INSERT INTO partners (name, code, user_id) VALUES (?, ?, ?)",
            (name.strip(), code.strip().upper(), user_id)
        )
        self.conn.commit()
        return self.cursor.lastrowid

    def list_partners(self) -> list[dict]:
        self.cursor.execute("SELECT * FROM partners ORDER BY id DESC")
        return [dict(row) for row in self.cursor.fetchall()]

    def get_partner(self, partner_id: int) -> Optional[dict]:
        self.cursor.execute("SELECT * FROM partners WHERE id = ?", (partner_id,))
        row = self.cursor.fetchone()
        return dict(row) if row else None

    def get_partner_by_code(self, code: str) -> Optional[dict]:
        self.cursor.execute(
            "SELECT * FROM partners WHERE code = ? AND is_active = 1",
            ((code or "").strip().upper(),)
        )
        row = self.cursor.fetchone()
        return dict(row) if row else None

    def get_partner_by_user(self, user_id: int) -> Optional[dict]:
        self.cursor.execute(
            "SELECT * FROM partners WHERE user_id = ? AND is_active = 1 ORDER BY id DESC LIMIT 1",
            (user_id,)
        )
        row = self.cursor.fetchone()
        return dict(row) if row else None

    def update_partner_field(self, partner_id: int, field: str, value):
        allowed = {
            "name", "code", "user_id", "card_number", "card_number_tt",
            "crypto_token", "stars_username", "stars_bot_url", "stars_session", "is_active",
        }
        if field not in allowed:
            raise ValueError(field)
        self.cursor.execute(f"UPDATE partners SET {field} = ? WHERE id = ?", (value, partner_id))
        self.conn.commit()

    def delete_partner(self, partner_id: int):
        self.cursor.execute("DELETE FROM partner_prices WHERE partner_id = ?", (partner_id,))
        self.cursor.execute("DELETE FROM partners WHERE id = ?", (partner_id,))
        self.cursor.execute("UPDATE users SET partner_id = NULL WHERE partner_id = ?", (partner_id,))
        self.conn.commit()

    def bind_user_partner(self, user_id: int, partner_id: int):
        self.cursor.execute(
            "UPDATE users SET partner_id = ? WHERE user_id = ?",
            (partner_id, user_id)
        )
        self.conn.commit()

    def get_user_partner(self, user_id: int) -> Optional[dict]:
        self.cursor.execute("SELECT partner_id FROM users WHERE user_id = ?", (user_id,))
        row = self.cursor.fetchone()
        if not row or not row[0]:
            return None
        return self.get_partner(int(row[0]))

    def get_partner_price(self, partner_id: int, tariff_key: str) -> Optional[dict]:
        self.cursor.execute(
            "SELECT * FROM partner_prices WHERE partner_id = ? AND tariff_key = ?",
            (partner_id, tariff_key)
        )
        row = self.cursor.fetchone()
        return dict(row) if row else None

    def set_partner_price(self, partner_id: int, tariff_key: str, field: str, value):
        if field not in ("price", "price_usd", "price_stars"):
            raise ValueError(field)
        self.cursor.execute(
            "INSERT INTO partner_prices (partner_id, tariff_key, price, price_usd, price_stars) "
            "VALUES (?, ?, NULL, NULL, NULL) "
            "ON CONFLICT(partner_id, tariff_key) DO NOTHING",
            (partner_id, tariff_key)
        )
        self.cursor.execute(
            f"UPDATE partner_prices SET {field} = ? WHERE partner_id = ? AND tariff_key = ?",
            (value, partner_id, tariff_key)
        )
        self.conn.commit()

    def count_partner_users(self, partner_id: int) -> int:
        self.cursor.execute("SELECT COUNT(*) FROM users WHERE partner_id = ?", (partner_id,))
        return int(self.cursor.fetchone()[0] or 0)


db = Database()

# ==================== FSM ====================
class BroadcastState(StatesGroup):
    waiting_content = State()
    waiting_confirm = State()

class PaymentState(StatesGroup):
    waiting_screenshot = State()

class AdminSetPriceState(StatesGroup):
    waiting_price = State()


class AdminTtGirlState(StatesGroup):
    waiting_name = State()
    waiting_videos = State()
    waiting_photos = State()
    waiting_description = State()
    waiting_section_text = State()
    waiting_girl_text = State()


class AdminSettingsState(StatesGroup):
    waiting_card = State()
    waiting_card_tt = State()
    waiting_channel_tt = State()

class AdminMakeLinkState(StatesGroup):
    waiting_user = State()

class AdminPromoState(StatesGroup):
    waiting_code = State()
    waiting_discount = State()
    waiting_max_uses = State()
    waiting_delete = State()

class UserPromoState(StatesGroup):
    waiting_promo = State()

class ReviewState(StatesGroup):
    waiting_mode = State()
    waiting_content = State()

class AdminScheduleReviewState(StatesGroup):
    waiting_content = State()
    waiting_custom_interval = State()

class AdminPartnerState(StatesGroup):
    waiting_name = State()
    waiting_code = State()
    waiting_user_id = State()
    waiting_value = State()

class PartnerPriceState(StatesGroup):
    waiting_price = State()

class ReferralWithdrawState(StatesGroup):
    waiting_wallet = State()

class AdminReferralState(StatesGroup):
    waiting_setting = State()
    waiting_txid = State()

# ==================== КЛАВИАТУРЫ ====================
def main_menu_kb(user_id: Optional[int] = None):
    buttons = [
        [ibtn("Испытай Удачу", web_app=WebAppInfo(url=MINI_APP_URL), style="primary")],
        [ibtn("Купить доступ", "box", callback_data="buy_access", style="success")],
        [ibtn("ТТ Девушки", "smile", callback_data="tt_section")],
    ]
    review_row = [ibtn("⭐ Отзывы", url="https://t.me/Polag_Otz")]
    if user_id and db.has_any_tariff(user_id):
        review_row.append(ibtn("Оставить отзыв", "write", callback_data="leave_review"))
    buttons.append(review_row)
    buttons.append([
        ibtn("Вопросы", "info", callback_data="faq_spam"),
        ibtn("💬 Поддержка", url=f"https://t.me/{SUPPORT_USERNAME}"),
    ])
    if user_id:
        buttons.append([ibtn("Партнёрская программа", "growth", callback_data="referral_program")])
    if user_id and user_id in ADMIN_IDS:
        buttons.append([ibtn("Админ", "settings", callback_data="go_admin")])
    elif user_id and db.get_partner_by_user(user_id):
        buttons.append([ibtn("Мои цены", "coin", callback_data="partner_prices")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def tariffs_kb(user_id: int, promo_applied: Optional[dict] = None):
    tariffs = db.get_tariffs()
    user_tariffs = db.get_user_tariffs(user_id)
    buttons = []
    tariffs = sorted(tariffs, key=_tariff_sort_key)
    for t in tariffs:
        if t["key"] == TT_KEY:
            continue
        bought = t['key'] in user_tariffs
        price = t['price']
        if promo_applied:
            discount = promo_applied['discount_percent']
            price = int(price * (100 - discount) / 100)
        videos, photos = get_tariff_content(t)
        text = format_tariff_button(t["name"], price, videos, photos, bought, t["key"])
        if bought:
            icon = "check"
        elif t["key"] == BUNDLE_KEY:
            icon = "box"
        elif t["key"] == TT_KEY:
            icon = "heart"
        else:
            icon = "tag"
        buttons.append([ibtn(text, icon, callback_data=f"buy_tariff:{t['key']}")])
    if not promo_applied:
        buttons.append([ibtn("Ввести промокод", "tag", callback_data="enter_promo")])
    else:
        buttons.append([ibtn("Промокод применён", "check", callback_data="noop")])
    buttons.append([ibtn("Назад", "down", callback_data="go_main")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def access_kb(tariff_key: str):
    if tariff_key == BUNDLE_KEY:
        return InlineKeyboardMarkup(inline_keyboard=[
            [ibtn("Получить все 6 ссылок", "box", callback_data="get_bundle_links")],
            [ibtn("В меню", "home", callback_data="go_main")],
        ])
    return InlineKeyboardMarkup(inline_keyboard=[
        [ibtn("Получить ссылку", "link", callback_data=f"get_link_for:{tariff_key}")],
        [ibtn("В меню", "home", callback_data="go_main")],
    ])


TT_SECTION_DEFAULT = (
    "Короткий сборник с ТТ. Выбери девушку — внутри видео и фото.\n"
    "После оплаты придёт одноразовая ссылка в приват."
)


def tt_section_text() -> str:
    raw = db.get_setting("tt_section_text") or TT_SECTION_DEFAULT
    videos, photos = db.tt_totals()
    return (
        f"{tg_e('heart')} <b>ТТ Девушки</b>\n\n"
        f"{apply_pe(raw)}\n\n"
        f"{tg_e('media')} {_num(videos)} видео · {_num(photos)} фото"
    )


def tt_section_kb():
    girls = db.get_tt_girls()
    rows = []
    for g in girls:
        mark = g.get("mark") or "✦"
        rows.append([ibtn(
            f"{mark} {g['name']}",
            "profile",
            callback_data=f"tt_girl:{g['id']}"
        )])
    rows.append([ibtn("Купить всех", "box", callback_data="tt_buy_all")])
    rows.append([ibtn("Назад", "down", callback_data="go_main")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def format_tt_girl_page(girl: dict, price: int) -> str:
    mark = girl.get("mark") or "✦"
    bio = (girl.get("description") or "").strip()
    lines = [
        f"{tg_e('heart')} <b>{mark} {girl['name']}</b>",
        "─────────────",
        f"{_card_row('видео', font_num(int(girl.get('videos') or 0)))}",
        f"{_card_row('фото', font_num(int(girl.get('photos') or 0)))}",
        f"{_card_row('цена', font_num(price) + '₽')}",
    ]
    if bio:
        lines.extend(["", apply_pe(bio)])
    lines.extend(["", f"{tg_e('wallet')} <b>Способ оплаты</b>"])
    return "\n".join(lines)


def review_mode_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [ibtn("Анонимно", "hidden", callback_data="review_mode:anon")],
        [ibtn("Не анонимно", "profile", callback_data="review_mode:named")],
        [ibtn("Назад", "down", callback_data="go_main")]
    ])

def review_admin_kb(review_id: int):
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            ibtn("Одобрить", "check", callback_data=f"approve_rev:{review_id}"),
            ibtn("Отклонить", "cross", callback_data=f"reject_rev:{review_id}")
        ]
    ])

def admin_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [ibtn("Рассылка", "megaphone", callback_data="admin_broadcast")],
        [ibtn("Вкл/Выкл рассылку", "bell", callback_data="admin_toggle_broadcast")],
        [ibtn("Изменить цены", "coin", callback_data="admin_setprice")],
        [ibtn("Реквизиты", "wallet", callback_data="admin_requisites")],
        [ibtn("Реферальные выплаты", "send_money", callback_data="ref_admin")],
        [ibtn("ТТ Девушку", "heart", callback_data="admin_ttgirls")],
        [ibtn("Промокоды", "tag", callback_data="admin_promo")],
        [ibtn("Отзывы по расписанию", "calendar", callback_data="admin_sched_reviews")],
        [ibtn("Создать ссылку", "link", callback_data="admin_makelink")],
        [ibtn("Создать ссылки на все каналы", "box", callback_data="admin_link_all")],
        [ibtn("Прем эмодзи", "smile", callback_data="admin_pe_help")],
        [ibtn("В меню", "home", callback_data="go_main")]
    ])


def _fmt_dt(value) -> str:
    if not value:
        return "—"
    if isinstance(value, datetime):
        dt = value
    else:
        try:
            dt = datetime.fromisoformat(str(value))
        except Exception:
            return str(value)
    return dt.strftime("%d.%m %H:%M")


def _fmt_interval(hours: int) -> str:
    hours = int(hours or 0)
    if hours >= 168 and hours % 168 == 0:
        w = hours // 168
        return f"каждую {w} нед." if w == 1 else f"каждые {w} нед."
    if hours >= 24 and hours % 24 == 0:
        d = hours // 24
        return "каждый день" if d == 1 else f"каждые {d} дн."
    return "каждый час" if hours == 1 else f"каждые {hours} ч."


def schedule_reviews_text() -> str:
    settings = db.get_review_schedule()
    queued = db.count_queued_reviews()
    nxt = db.get_next_queued_review()
    status = "▶️ включено" if settings.get("enabled") else "⏸ выключено"
    return (
        f"{tg_e('calendar')} <b>Отзывы по расписанию</b>\n\n"
        f"Статус: <b>{status}</b>\n"
        f"Интервал: <b>{_fmt_interval(settings.get('interval_hours') or 24)}</b>\n"
        f"В очереди: <b>{queued}</b>\n"
        f"Следующий пост: <b>{_fmt_dt(nxt['scheduled_at'] if nxt else None)}</b>\n"
        f"Последний пост: <b>{_fmt_dt(settings.get('last_posted_at'))}</b>\n\n"
        "Кидай заготовки текстом или фото+подпись — бот сам разложит по времени "
        "и будет постить в канал отзывов."
    )


def schedule_reviews_kb():
    settings = db.get_review_schedule()
    enabled = bool(settings.get("enabled"))
    toggle = "⏸ Выключить автопост" if enabled else "▶️ Включить автопост"
    return InlineKeyboardMarkup(inline_keyboard=[
        [ibtn("Добавить отзывы", "add_text", callback_data="sched_add")],
        [ibtn("Очередь", "file", callback_data="sched_list")],
        [ibtn("Интервал", "clock", callback_data="sched_interval")],
        [ibtn(toggle.replace("⏸ ", "").replace("▶️ ", ""), "bell", callback_data="sched_toggle")],
        [ibtn("Постить следующий сейчас", "send", callback_data="sched_post_now")],
        [ibtn("Очистить очередь", "trash", callback_data="sched_clear")],
        [ibtn("Назад", "down", callback_data="go_admin")],
    ])


def schedule_interval_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="3 часа", callback_data="sched_int:3"),
            InlineKeyboardButton(text="6 часов", callback_data="sched_int:6"),
            InlineKeyboardButton(text="12 часов", callback_data="sched_int:12"),
        ],
        [
            InlineKeyboardButton(text="1 день", callback_data="sched_int:24"),
            InlineKeyboardButton(text="2 дня", callback_data="sched_int:48"),
            InlineKeyboardButton(text="3 дня", callback_data="sched_int:72"),
        ],
        [
            InlineKeyboardButton(text="1 неделя", callback_data="sched_int:168"),
            InlineKeyboardButton(text="2 недели", callback_data="sched_int:336"),
        ],
        [ibtn("Свой интервал", "pencil", callback_data="sched_int_custom")],
        [ibtn("Назад", "down", callback_data="admin_sched_reviews")],
    ])

def admin_promo_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [ibtn("Создать промокод", "add_text", callback_data="admin_promo_create")],
        [ibtn("Список промокодов", "file", callback_data="admin_promo_list")],
        [ibtn("Удалить промокод", "trash", callback_data="admin_promo_delete")],
        [ibtn("Назад", "down", callback_data="go_admin")]
    ])

def payment_admin_kb(payment_id: int):
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            ibtn("Подтвердить оплату", "check", callback_data=f"approve_pay:{payment_id}"),
            ibtn("Отклонить", "cross", callback_data=f"reject_pay:{payment_id}")
        ]
    ])

def broadcast_confirm_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [ibtn("Разослать всем", "send", callback_data="broadcast_send")],
        [ibtn("Отменить", "cross", callback_data="broadcast_cancel")]
    ])

# ==================== BOT SETUP ====================
bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
storage = MemoryStorage()
dp = Dispatcher(storage=storage)
router = Router()
dp.include_router(router)


REFERRAL_COMMISSION_PERCENT = 40.0
REFERRAL_MIN_WITHDRAW_RUB_DEFAULT = 500.0


def _referral_rate(key: str) -> float:
    try:
        return max(0.0, float(db.get_setting(key, "0") or 0))
    except (TypeError, ValueError):
        return 0.0


def _referral_min_withdraw() -> float:
    try:
        return max(1.0, float(db.get_setting("referral_min_withdraw_rub", str(REFERRAL_MIN_WITHDRAW_RUB_DEFAULT)) or REFERRAL_MIN_WITHDRAW_RUB_DEFAULT))
    except (TypeError, ValueError):
        return REFERRAL_MIN_WITHDRAW_RUB_DEFAULT


def _money_rub(value: float) -> str:
    return f"{float(value or 0):,.2f}".replace(",", " ") + " ₽"


def _payout_quote(balance_rub: float, rub_per_unit: float, precision: int) -> tuple[float, float]:
    if balance_rub <= 0 or rub_per_unit <= 0:
        return 0.0, 0.0
    quantum = Decimal("1") if precision == 0 else Decimal("1").scaleb(-precision)
    payout = (Decimal(str(balance_rub)) / Decimal(str(rub_per_unit))).quantize(quantum, rounding=ROUND_DOWN)
    reserved_rub = (payout * Decimal(str(rub_per_unit))).quantize(Decimal("0.01"), rounding=ROUND_DOWN)
    return float(payout), float(reserved_rub)


def _base_tariff_price_rub(user_id: int, tariff: dict) -> float:
    price = float(tariff.get("price") or 0)
    partner = db.get_user_partner(user_id)
    if partner:
        override = db.get_partner_price(partner["id"], tariff.get("key"))
        if override and override.get("price") is not None:
            price = float(override["price"])
    return max(0.0, price)


async def _user_referral_link(user_id: int) -> str:
    username = db.get_setting("bot_username") or ""
    try:
        me = await bot.get_me()
        if me.username:
            username = me.username
            db.set_setting("bot_username", username)
    except Exception:
        pass
    if not username:
        return f"https://t.me/?start=r_{int(user_id)}"
    return f"https://t.me/{username}?start=r_{int(user_id)}"


async def _award_referral_commission(buyer_user_id: int, source_ref: str, amount_rub: float, tariff_key: str):
    if not amount_rub or float(amount_rub) <= 0:
        tariff = db.get_tariff(tariff_key) if tariff_key else None
        amount_rub = float((tariff or {}).get("price") or 0)
    try:
        percent = float(db.get_setting("referral_commission_percent", str(REFERRAL_COMMISSION_PERCENT)) or REFERRAL_COMMISSION_PERCENT)
    except (TypeError, ValueError):
        percent = REFERRAL_COMMISSION_PERCENT
    result = db.credit_referral_commission(
        buyer_user_id=buyer_user_id, source_ref=source_ref, tariff_key=tariff_key,
        purchase_rub=float(amount_rub or 0), percent=percent
    )
    if not result:
        return
    try:
        await bot.send_message(
            result["referrer_user_id"],
            f"💸 <b>Новое реферальное начисление!</b>\n\n"
            f"Покупка приглашённого: <b>{_money_rub(result['purchase_rub'])}</b>\n"
            f"Ваш процент: <b>{percent:g}%</b>\n"
            f"Начислено: <b>{_money_rub(result['commission_rub'])}</b>\n"
            f"Доступный баланс: <b>{_money_rub(result['available_rub'])}</b>",
        )
    except Exception as e:
        logger.warning(f"Не удалось уведомить реферера {result['referrer_user_id']}: {e}")


def _referral_program_text(user_id: int, link: str) -> str:
    stats = db.get_referral_stats(user_id)
    percent = db.get_setting("referral_commission_percent", str(REFERRAL_COMMISSION_PERCENT))
    return (
        "💎 <b>Партнёрская программа</b>\n\n"
        f"Получайте <b>{html.escape(str(percent))}%</b> с подтверждённых покупок приглашённых пользователей.\n\n"
        f"🔗 Ваша ссылка:\n<code>{html.escape(link)}</code>\n\n"
        f"👥 Приглашено: <b>{stats['invited']}</b>\n"
        f"🛒 Покупателей: <b>{stats['buyers']}</b>\n"
        f"💰 Всего начислено: <b>{_money_rub(stats['total_earned_rub'])}</b>\n"
        f"🟢 Доступно: <b>{_money_rub(stats['available_rub'])}</b>\n"
        f"🕓 На выплате: <b>{_money_rub(stats['reserved_rub'])}</b>\n"
        f"✅ Выплачено: <b>{_money_rub(stats['paid_rub'])}</b>\n\n"
        f"Минимальная выплата: <b>{_money_rub(_referral_min_withdraw())}</b>\n"
        "Начисление появляется только после подтверждения оплаты. Саморефералы не засчитываются."
    )


def _referral_program_kb(link: str):
    share_url = "https://t.me/share/url?url=" + quote(link, safe="") + "&text=" + quote("Заходи по моей ссылке!", safe="")
    return InlineKeyboardMarkup(inline_keyboard=[
        [ibtn("Поделиться ссылкой", "link", url=share_url)],
        [ibtn("Вывести средства", "send_money", callback_data="ref_withdraw")],
        [ibtn("История операций", "stats", callback_data="ref_history")],
        [ibtn("Обновить", "loading", callback_data="referral_program")],
        [ibtn("Назад", "down", callback_data="go_main")],
    ])


def _referral_admin_text() -> str:
    return (
        "⚙️ <b>Настройки реферальной программы</b>\n\n"
        f"Комиссия: <b>{db.get_setting('referral_commission_percent', '40')}%</b>\n"
        f"Минимальный вывод: <b>{_money_rub(_referral_min_withdraw())}</b>\n\n"
        f"Курс выплаты Stars: <b>{_referral_rate('referral_rub_per_star') or 'не задан'} ₽ / ⭐</b>\n"
        f"Курс выплаты USDT: <b>{_referral_rate('referral_rub_per_usdt') or 'не задан'} ₽ / USDT</b>\n"
        f"Курс выплаты TON: <b>{_referral_rate('referral_rub_per_ton') or 'не задан'} ₽ / TON</b>\n\n"
        f"Ожидают обработки: <b>{db.count_pending_withdrawals()}</b>"
    )


def _referral_admin_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [ibtn("Заявки на вывод", "file", callback_data="ref_admin_requests")],
        [ibtn("Курс Stars · ₽ за 1 ⭐", "gift", callback_data="ref_admin_setting:referral_rub_per_star")],
        [ibtn("Курс USDT · ₽ за 1 USDT", "cryptobot", callback_data="ref_admin_setting:referral_rub_per_usdt")],
        [ibtn("Курс TON · ₽ за 1 TON", "coin", callback_data="ref_admin_setting:referral_rub_per_ton")],
        [ibtn("Минимальная выплата · ₽", "wallet", callback_data="ref_admin_setting:referral_min_withdraw_rub")],
        [ibtn("Назад", "down", callback_data="go_admin")],
    ])


def _withdrawal_admin_text(req: dict) -> str:
    status_names = {"PENDING": "Ожидает", "PAID": "Выплачено", "REJECTED": "Отклонено"}
    return (
        f"💸 <b>Заявка на вывод #{req['id']}</b>\n\n"
        f"Пользователь: <code>{req['user_id']}</code>\n"
        f"Метод: <b>{html.escape(str(req['method']))}</b>\n"
        f"Валюта: <b>{html.escape(str(req['asset']))}</b>\n"
        f"Сеть: <b>{html.escape(str(req['network']))}</b>\n"
        f"Реквизиты: <code>{html.escape(str(req['destination']))}</code>\n"
        f"Списать с баланса: <b>{_money_rub(req['amount_rub'])}</b>\n"
        f"К выплате: <b>{req['payout_amount']:g} {html.escape(str(req['asset']))}</b>\n"
        f"Статус: <b>{status_names.get(req['status'], req['status'])}</b>\n"
        f"Создана: {html.escape(str(req.get('created_at') or '—'))}"
    )


def _withdrawal_admin_kb(request_id: int):
    return InlineKeyboardMarkup(inline_keyboard=[
        [ibtn("Отметить выплаченной", "check", callback_data=f"ref_admin_paid:{request_id}")],
        [ibtn("Отклонить и вернуть баланс", "cross", callback_data=f"ref_admin_reject:{request_id}")],
        [ibtn("К списку", "down", callback_data="ref_admin_requests")],
    ])

# Telethon client
telethon_client = TelegramClient(StringSession(SESSION_STRING), API_ID, API_HASH)
star_clients = [telethon_client]
_star_client_keys = {SESSION_STRING}

# ==================== ВНЕШНИЕ API ====================
async def create_crypto_invoice(amount: float, description: str, token: Optional[str] = None) -> Optional[dict]:
    """Возвращает {'pay_url': ..., 'invoice_id': ...} или None"""
    url = "https://pay.crypt.bot/api/createInvoice"
    headers = {"Crypto-Pay-API-Token": (token or owner_crypto_token())}
    payload = {
        "asset": "USDT",
        "amount": str(amount),
        "description": description,
        "hidden_message": "Спасибо за оплату!",
        "payload": "internal_bot_payment",
        "allow_comments": False,
        "allow_anonymous": False,
    }
    async with aiohttp.ClientSession() as session:
        try:
            async with session.post(url, headers=headers, json=payload) as resp:
                if resp.content_type != "application/json":
                    text = await resp.text()
                    logger.error(f"CryptoBot createInvoice non-JSON ({resp.status}): {text[:200]}")
                    return None
                data = await resp.json()
                if data.get("ok"):
                    result = data["result"]
                    return {
                        "pay_url": result["pay_url"],
                        "invoice_id": str(result["invoice_id"])
                    }
                else:
                    logger.error(f"CryptoBot API error: {data}")
                    return None
        except Exception as e:
            logger.error(f"CryptoBot API request failed: {e}")
            return None

async def check_crypto_invoice(invoice_id: str, token: Optional[str] = None) -> Optional[str]:
    """Возвращает status: 'paid' / 'active' / ... или None. С ретраями."""
    url = "https://pay.crypt.bot/api/getInvoices"
    headers = {"Crypto-Pay-API-Token": (token or owner_crypto_token())}
    params = {"invoice_ids": invoice_id}
    for attempt in range(3):
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, headers=headers, params=params) as resp:
                    if resp.content_type != "application/json":
                        text = await resp.text()
                        logger.warning(f"CryptoBot getInvoices non-JSON ({resp.status}): {text[:150]}")
                        await asyncio.sleep(2 * (attempt + 1))
                        continue
                    data = await resp.json()
                    if data.get("ok") and data["result"]["items"]:
                        return data["result"]["items"][0].get("status")
                    return None
        except Exception as e:
            logger.error(f"CryptoBot check failed (attempt {attempt + 1}): {e}")
            await asyncio.sleep(2 * (attempt + 1))
    return None

async def platega_create_transaction(amount: float, method_key: str, description: str,
                                     payload: str, return_url: str) -> Optional[dict]:
    """Создаёт счёт в Platega. Возвращает {'transaction_id', 'pay_url'} или None."""
    url = f"{PLATEGA_BASE_URL}/transaction/process"
    headers = {
        "X-MerchantId": PLATEGA_MERCHANT_ID,
        "X-Secret": PLATEGA_SECRET,
        "Content-Type": "application/json",
    }
    body = {
        "paymentMethod": PLATEGA_METHODS[method_key],
        "paymentDetails": {"amount": float(amount), "currency": "RUB"},
        "description": description,
        "return": return_url,
        "failedUrl": return_url,
        "payload": payload,
    }
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=25)) as session:
            async with session.post(url, headers=headers, json=body) as resp:
                text = await resp.text()
                if resp.status != 200:
                    logger.error(f"Platega create failed ({resp.status}): {text[:300]}")
                    return None
                data = json.loads(text)
                tid = data.get("transactionId")
                redirect = data.get("redirect")
                if not tid or not redirect:
                    logger.error(f"Platega create: unexpected response: {text[:300]}")
                    return None
                return {"transaction_id": str(tid), "pay_url": str(redirect)}
    except Exception as e:
        logger.error(f"Platega create request failed: {e}")
        return None


async def platega_get_status(transaction_id: str) -> Optional[str]:
    """Возвращает статус: PENDING / CONFIRMED / CANCELED / CHARGEBACKED или None."""
    url = f"{PLATEGA_BASE_URL}/transaction/{transaction_id}"
    headers = {"X-MerchantId": PLATEGA_MERCHANT_ID, "X-Secret": PLATEGA_SECRET}
    for attempt in range(2):
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as session:
                async with session.get(url, headers=headers) as resp:
                    text = await resp.text()
                    if resp.status != 200:
                        logger.warning(f"Platega status {transaction_id} ({resp.status}): {text[:200]}")
                        await asyncio.sleep(2)
                        continue
                    data = json.loads(text)
                    st = data.get("status")
                    return str(st).upper() if st else None
        except Exception as e:
            logger.error(f"Platega status failed (attempt {attempt + 1}): {e}")
            await asyncio.sleep(2)
    return None


async def deliver_message_with_pe(src: Message, chat_id: int, reply_markup=None):
    """Копирует пост. Если в тексте есть :heart: / {fire} — пересобирает HTML."""
    raw_text = src.text or src.caption or ""
    if not has_pe_shortcodes(raw_text):
        await src.copy_to(chat_id=chat_id, reply_markup=reply_markup)
        return
    html = apply_pe(getattr(src, "html_text", None) or raw_text)
    caption = apply_pe(src.caption or "")
    if src.photo:
        await bot.send_photo(
            chat_id,
            src.photo[-1].file_id,
            caption=caption[:1024] if caption else None,
            reply_markup=reply_markup,
        )
        return
    if src.video:
        await bot.send_video(
            chat_id,
            src.video.file_id,
            caption=caption[:1024] if caption else None,
            reply_markup=reply_markup,
        )
        return
    if src.animation:
        await bot.send_animation(
            chat_id,
            src.animation.file_id,
            caption=caption[:1024] if caption else None,
            reply_markup=reply_markup,
        )
        return
    if src.document:
        await bot.send_document(
            chat_id,
            src.document.file_id,
            caption=caption[:1024] if caption else None,
            reply_markup=reply_markup,
        )
        return
    await bot.send_message(chat_id, html, reply_markup=reply_markup)


# ==================== HANDLERS ====================
@router.message(CommandStart())
async def cmd_start(message: Message):
    user = message.from_user
    db.add_user(user.id, user.username or user.full_name)
    payload = ""
    if message.text and " " in message.text:
        payload = message.text.split(maxsplit=1)[1].strip()
    bound = None
    referral_bound = False
    if payload.lower().startswith("r_"):
        try:
            referral_bound = db.bind_referral(int(payload[2:]), user.id)
        except (TypeError, ValueError):
            referral_bound = False
    code = payload[2:] if payload.lower().startswith("p_") else payload
    if code and db.get_partner_by_code(code):
        bound = db.get_partner_by_code(code)
        db.bind_user_partner(user.id, bound["id"])
    text = f"{tg_e('party')} <b>Добро пожаловать!</b>\nВыберите интересующий вас раздел."
    if bound:
        text += f"\n\n<i>Вход по ссылке {bound['code']}</i>"
    if referral_bound:
        text += "\n\n🎁 Вы пришли по приглашению. При подтверждённой покупке пригласивший получит партнёрское вознаграждение."
    await message.answer(text, reply_markup=main_menu_kb(user.id))

@router.callback_query(F.data == "go_main")
async def go_main(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text(f"{tg_e('home')} <b>Главное меню</b>", reply_markup=main_menu_kb(callback.from_user.id))
    await callback.answer()


async def _prepare_tt_purchase(state: FSMContext, user_id: int, girl_id: Optional[int] = None):
    tariff = db.get_tariff(TT_KEY)
    if not tariff:
        return None
    data = await state.get_data()
    promo_applied = data.get("promo_applied")
    _partner, price_rub, _usd, _stars = priced_tariff(user_id, tariff, promo_applied)
    await state.update_data(
        tariff_key=TT_KEY,
        tariff_price=price_rub,
        tariff_name=tariff["name"],
        promo_code=promo_applied["code"] if promo_applied else None,
        tt_girl_id=girl_id,
    )
    return tariff, price_rub


def _tt_pay_kb(promo_applied: Optional[dict] = None):
    kb_buttons = [
        [ibtn("Platega", "wallet", callback_data="pay_platega")],
        [ibtn("Криптой", "cryptobot", callback_data="pay_crypto")],
        [ibtn("Telegram Stars", "gift", callback_data="pay_stars")],
    ]
    if not promo_applied:
        kb_buttons.append([ibtn("Ввести промокод", "tag", callback_data="enter_promo")])
    else:
        kb_buttons.append([ibtn("Промокод применён", "check", callback_data="noop")])
    kb_buttons.append([ibtn("Назад", "down", callback_data="tt_section")])
    return InlineKeyboardMarkup(inline_keyboard=kb_buttons)


@router.callback_query(F.data == "tt_section")
async def tt_section(callback: CallbackQuery, state: FSMContext):
    await state.update_data(tt_girl_id=None)
    await callback.message.edit_text(tt_section_text(), reply_markup=tt_section_kb())
    await callback.answer()


@router.callback_query(F.data.startswith("tt_girl:"))
async def tt_girl_open(callback: CallbackQuery, state: FSMContext):
    girl_id = int(callback.data.split(":", 1)[1])
    girl = db.get_tt_girl(girl_id)
    if not girl:
        await callback.answer("Девушка не найдена.", show_alert=True)
        return
    prepared = await _prepare_tt_purchase(state, callback.from_user.id, girl_id)
    if not prepared:
        await callback.answer("Тариф не найден.", show_alert=True)
        return
    tariff, price_rub = prepared
    data = await state.get_data()
    await callback.message.edit_text(
        format_tt_girl_page(girl, price_rub),
        reply_markup=_tt_pay_kb(data.get("promo_applied")),
    )
    await callback.answer()


@router.callback_query(F.data == "tt_buy_all")
async def tt_buy_all(callback: CallbackQuery, state: FSMContext):
    prepared = await _prepare_tt_purchase(state, callback.from_user.id, None)
    if not prepared:
        await callback.answer("Тариф не найден.", show_alert=True)
        return
    tariff, price_rub = prepared
    videos, photos = get_tariff_content(tariff)
    data = await state.get_data()
    text = (
        f"{format_tariff_card(tariff['name'], price_rub, videos, photos, TT_KEY)}\n\n"
        f"{tg_e('wallet')} <b>Способ оплаты</b>"
    )
    await callback.message.edit_text(text, reply_markup=_tt_pay_kb(data.get("promo_applied")))
    await callback.answer()


@router.callback_query(F.data == "faq_spam")
async def faq_spam(callback: CallbackQuery):
    await callback.message.edit_text(
        f"{tg_e('info')} <b>Частые вопросы</b>\n\n"
        "Если у вас <b>спам-блок</b> в Telegram:\n"
        "• Подождите 24 часа после регистрации аккаунта\n"
        "• Напишите напрямую через скрин\n"
        "• Попробуйте открыть ссылку через VPN или с другого аккаунта\n\n"
        "Если бот не отвечает — напишите в поддержку вручную.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ibtn("Написать в поддержку", "profile", url=f"https://t.me/{SUPPORT_USERNAME}")],
            [ibtn("Назад", "down", callback_data="go_main")]
        ])
    )
    await callback.answer()

# ==================== РЕФЕРАЛЬНАЯ ПРОГРАММА И ВЫПЛАТЫ ====================
@router.callback_query(F.data == "referral_program")
async def referral_program(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    link = await _user_referral_link(callback.from_user.id)
    await callback.message.edit_text(
        _referral_program_text(callback.from_user.id, link),
        reply_markup=_referral_program_kb(link)
    )
    await callback.answer()


@router.callback_query(F.data == "ref_withdraw")
async def referral_withdraw_menu(callback: CallbackQuery):
    balance = db.get_affiliate_balance(callback.from_user.id)
    available = float(balance.get("available_rub") or 0)
    minimum = _referral_min_withdraw()
    rows = []
    can_withdraw = available >= minimum
    if can_withdraw and _referral_rate("referral_rub_per_star") > 0:
        rows.append([ibtn("Telegram Stars", "gift", callback_data="ref_withdraw:stars")])
    if can_withdraw and _referral_rate("referral_rub_per_usdt") > 0:
        rows.append([ibtn("USDT · TRC20", "cryptobot", callback_data="ref_crypto:usdt_trc20")])
        rows.append([ibtn("USDT · TON", "cryptobot", callback_data="ref_crypto:usdt_ton")])
    if can_withdraw and _referral_rate("referral_rub_per_ton") > 0:
        rows.append([ibtn("TON", "coin", callback_data="ref_crypto:ton")])
    rows.append([ibtn("Назад", "down", callback_data="referral_program")])
    text = (
        "💸 <b>Вывод партнёрского баланса</b>\n\n"
        f"Доступно: <b>{_money_rub(available)}</b>\n"
        f"Минимум: <b>{_money_rub(minimum)}</b>\n\n"
        "Выводится максимально доступная сумма по курсу, установленному администратором. "
        "После создания заявки сумма резервируется до выплаты или отклонения."
    )
    if available < minimum:
        text += "\n\nПока недостаточно средств для минимальной выплаты."
    elif not rows[:-1]:
        text += "\n\nСпособы выплаты пока не настроены администратором."
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
    await callback.answer()


@router.callback_query(F.data == "ref_withdraw:stars")
async def referral_withdraw_stars(callback: CallbackQuery):
    user = callback.from_user
    if not user.username:
        await callback.answer("Сначала установите username в Telegram, чтобы получить Stars.", show_alert=True)
        return
    rate = _referral_rate("referral_rub_per_star")
    balance = db.get_affiliate_balance(user.id)
    payout, amount_rub = _payout_quote(float(balance.get("available_rub") or 0), rate, 0)
    if rate <= 0 or amount_rub < _referral_min_withdraw():
        await callback.answer("Недостаточно средств или курс Stars ещё не настроен.", show_alert=True)
        return
    destination = f"@{user.username} (Telegram ID: {user.id})"
    req = db.create_withdrawal_request(
        user.id, "Telegram Stars", "XTR", "Telegram", destination, amount_rub, payout
    )
    if not req:
        await callback.answer("Не удалось создать заявку. Обновите баланс и попробуйте снова.", show_alert=True)
        return
    for admin_id in ADMIN_IDS:
        try:
            await bot.send_message(admin_id, _withdrawal_admin_text(req), reply_markup=_withdrawal_admin_kb(req["id"]))
        except Exception as e:
            logger.warning(f"Не удалось отправить заявку на вывод админу {admin_id}: {e}")
    await callback.message.edit_text(
        f"✅ <b>Заявка #{req['id']} создана</b>\n\n"
        f"К выплате: <b>{payout:g} ⭐</b>\n"
        f"Получатель: <b>@{html.escape(user.username)}</b>\n"
        f"Зарезервировано: <b>{_money_rub(amount_rub)}</b>\n\n"
        "Выплата Stars проводится администратором вручную. После обработки придёт уведомление.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ibtn("К партнёрской программе", "growth", callback_data="referral_program")],
            [ibtn("В меню", "home", callback_data="go_main")],
        ])
    )
    await callback.answer("Заявка отправлена")


@router.callback_query(F.data.startswith("ref_crypto:"))
async def referral_crypto_choose(callback: CallbackQuery, state: FSMContext):
    choice = callback.data.split(":", 1)[1]
    options = {
        "usdt_trc20": ("USDT", "TRC20", "referral_rub_per_usdt", 2),
        "usdt_ton": ("USDT", "TON", "referral_rub_per_usdt", 2),
        "ton": ("TON", "TON", "referral_rub_per_ton", 4),
    }
    option = options.get(choice)
    if not option:
        await callback.answer("Неизвестная сеть.", show_alert=True)
        return
    asset, network, rate_key, precision = option
    rate = _referral_rate(rate_key)
    balance = db.get_affiliate_balance(callback.from_user.id)
    payout, amount_rub = _payout_quote(float(balance.get("available_rub") or 0), rate, precision)
    if rate <= 0 or amount_rub < _referral_min_withdraw():
        await callback.answer("Недостаточно средств или курс ещё не настроен.", show_alert=True)
        return
    await state.update_data(
        referral_asset=asset, referral_network=network, referral_rate_key=rate_key,
        referral_precision=precision, referral_payout=payout, referral_amount_rub=amount_rub
    )
    await state.set_state(ReferralWithdrawState.waiting_wallet)
    await callback.message.edit_text(
        f"💳 <b>Вывод {asset} · {network}</b>\n\n"
        f"К выплате: <b>{payout:g} {asset}</b>\n"
        f"Будет зарезервировано: <b>{_money_rub(amount_rub)}</b>\n\n"
        "Отправьте адрес своего кошелька. Проверьте сеть и адрес: после отправки заявки изменить их будет нельзя.\n"
        "Для отмены отправьте /cancel."
    )
    await callback.answer()


@router.message(ReferralWithdrawState.waiting_wallet)
async def referral_wallet_received(message: Message, state: FSMContext):
    user = message.from_user
    wallet = (message.text or "").strip()
    if wallet in ("/cancel", "/start"):
        await state.clear()
        await message.answer("Заявка на вывод отменена.", reply_markup=main_menu_kb(user.id))
        return
    data = await state.get_data()
    network = data.get("referral_network")
    asset = data.get("referral_asset")
    if not wallet or any(ch.isspace() for ch in wallet):
        await message.answer("Адрес не должен быть пустым или содержать пробелы. Попробуйте ещё раз.")
        return
    if network == "TRC20":
        if not re.fullmatch(r"T[A-Za-z0-9]{33}", wallet):
            await message.answer("Похоже, адрес TRC20 неверного формата. Обычно он начинается с T и содержит 34 символа.")
            return
    elif not re.fullmatch(r"[A-Za-z0-9:_-]{20,120}", wallet):
        await message.answer("Проверьте адрес кошелька: допустимая длина — 20–120 символов.")
        return

    rate_key = data.get("referral_rate_key")
    rate = _referral_rate(rate_key)
    balance = db.get_affiliate_balance(user.id)
    precision = int(data.get("referral_precision") or 2)
    payout, amount_rub = _payout_quote(float(balance.get("available_rub") or 0), rate, precision)
    if rate <= 0 or amount_rub < _referral_min_withdraw():
        await state.clear()
        await message.answer("Недостаточно средств или курс изменился. Заявка не создана.", reply_markup=main_menu_kb(user.id))
        return

    req = db.create_withdrawal_request(
        user.id, f"Crypto · {asset}", asset, network, wallet, amount_rub, payout
    )
    if not req:
        await state.clear()
        await message.answer("Не удалось зарезервировать баланс. Обновите меню и попробуйте снова.", reply_markup=main_menu_kb(user.id))
        return
    await state.clear()
    for admin_id in ADMIN_IDS:
        try:
            await bot.send_message(admin_id, _withdrawal_admin_text(req), reply_markup=_withdrawal_admin_kb(req["id"]))
        except Exception as e:
            logger.warning(f"Не удалось отправить заявку на вывод админу {admin_id}: {e}")
    await message.answer(
        f"✅ <b>Заявка #{req['id']} создана</b>\n\n"
        f"К выплате: <b>{payout:g} {asset}</b>\n"
        f"Сеть: <b>{network}</b>\n"
        f"Адрес: <code>{html.escape(wallet)}</code>\n"
        f"Зарезервировано: <b>{_money_rub(amount_rub)}</b>\n\n"
        "Криптовалюта отправляется администратором вручную. После обработки придёт уведомление.",
        reply_markup=main_menu_kb(user.id)
    )


@router.callback_query(F.data == "ref_history")
async def referral_history(callback: CallbackQuery):
    user_id = callback.from_user.id
    earnings = db.get_user_referral_earnings(user_id, 8)
    withdrawals = db.get_user_withdrawal_requests(user_id, 8)
    lines = ["📊 <b>История партнёрской программы</b>", ""]
    lines.append("<b>Начисления:</b>")
    if earnings:
        for row in earnings:
            lines.append(
                f"• {html.escape(str(row.get('created_at') or ''))[:16]} · "
                f"покупка {_money_rub(row['purchase_rub'])} · "
                f"+{_money_rub(row['commission_rub'])}"
            )
    else:
        lines.append("Пока нет начислений.")
    lines.extend(["", "<b>Заявки на вывод:</b>"])
    status_names = {"PENDING": "ожидает", "PAID": "выплачено", "REJECTED": "отклонено"}
    if withdrawals:
        for row in withdrawals:
            lines.append(
                f"• #{row['id']} · {row['payout_amount']:g} {html.escape(str(row['asset']))} · "
                f"{status_names.get(row['status'], row['status'])}"
            )
    else:
        lines.append("Заявок пока нет.")
    await callback.message.edit_text(
        "\n".join(lines),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ibtn("Назад", "down", callback_data="referral_program")]
        ])
    )
    await callback.answer()


@router.callback_query(F.data == "ref_admin")
async def referral_admin(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет доступа.", show_alert=True)
        return
    await callback.message.edit_text(_referral_admin_text(), reply_markup=_referral_admin_kb())
    await callback.answer()


@router.callback_query(F.data == "ref_admin_requests")
async def referral_admin_requests(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет доступа.", show_alert=True)
        return
    requests = db.list_withdrawal_requests("PENDING", 25)
    rows = []
    for req in requests:
        rows.append([InlineKeyboardButton(
            text=f"#{req['id']} · {req['payout_amount']:g} {req['asset']} · ID {req['user_id']}",
            callback_data=f"ref_admin_req:{req['id']}"
        )])
    rows.append([ibtn("Назад", "down", callback_data="ref_admin")])
    text = "📥 <b>Заявки на вывод</b>\n\n" + ("Выберите заявку:" if requests else "Ожидающих заявок нет.")
    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows))
    await callback.answer()


@router.callback_query(F.data.startswith("ref_admin_req:"))
async def referral_admin_request(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет доступа.", show_alert=True)
        return
    try:
        request_id = int(callback.data.split(":", 1)[1])
    except ValueError:
        await callback.answer("Некорректный номер заявки.", show_alert=True)
        return
    req = db.get_withdrawal_request(request_id)
    if not req:
        await callback.answer("Заявка не найдена.", show_alert=True)
        return
    await callback.message.edit_text(_withdrawal_admin_text(req), reply_markup=_withdrawal_admin_kb(request_id))
    await callback.answer()


@router.callback_query(F.data.startswith("ref_admin_paid:"))
async def referral_admin_paid(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет доступа.", show_alert=True)
        return
    request_id = int(callback.data.split(":", 1)[1])
    req = db.get_withdrawal_request(request_id)
    if not req or req.get("status") != "PENDING":
        await callback.answer("Заявка уже обработана или не найдена.", show_alert=True)
        return
    if str(req.get("method", "")).startswith("Crypto"):
        await state.update_data(ref_admin_withdrawal_id=request_id)
        await state.set_state(AdminReferralState.waiting_txid)
        await callback.message.edit_text(
            f"Введите TXID транзакции для заявки #{request_id}.\n/cancel — отмена",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [ibtn("Отмена", "cross", callback_data=f"ref_admin_req:{request_id}")]
            ])
        )
        await callback.answer()
        return
    updated = db.complete_withdrawal_request(request_id, callback.from_user.id, "Stars paid manually")
    if not updated:
        await callback.answer("Не удалось завершить заявку.", show_alert=True)
        return
    try:
        await bot.send_message(updated["user_id"], f"✅ Заявка #{request_id} выплачена: <b>{updated['payout_amount']:g} ⭐</b>.")
    except Exception:
        pass
    await callback.message.edit_text(_withdrawal_admin_text(updated), reply_markup=InlineKeyboardMarkup(inline_keyboard=[
        [ibtn("К заявкам", "down", callback_data="ref_admin_requests")],
        [ibtn("Настройки", "settings", callback_data="ref_admin")],
    ]))
    await callback.answer("Выплата отмечена")


@router.callback_query(F.data.startswith("ref_admin_reject:"))
async def referral_admin_reject(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет доступа.", show_alert=True)
        return
    request_id = int(callback.data.split(":", 1)[1])
    updated = db.reject_withdrawal_request(request_id, callback.from_user.id)
    if not updated:
        await callback.answer("Заявка уже обработана или не найдена.", show_alert=True)
        return
    try:
        await bot.send_message(
            updated["user_id"],
            f"❌ Заявка #{request_id} отклонена. Сумма {_money_rub(updated['amount_rub'])} возвращена на ваш партнёрский баланс."
        )
    except Exception:
        pass
    await callback.message.edit_text(_withdrawal_admin_text(updated), reply_markup=InlineKeyboardMarkup(inline_keyboard=[
        [ibtn("К заявкам", "down", callback_data="ref_admin_requests")],
        [ibtn("Настройки", "settings", callback_data="ref_admin")],
    ]))
    await callback.answer("Баланс возвращён")


@router.callback_query(F.data.startswith("ref_admin_setting:"))
async def referral_admin_setting(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("Нет доступа.", show_alert=True)
        return
    key = callback.data.split(":", 1)[1]
    labels = {
        "referral_rub_per_star": "курс в рублях за 1 Telegram Star",
        "referral_rub_per_usdt": "курс в рублях за 1 USDT",
        "referral_rub_per_ton": "курс в рублях за 1 TON",
        "referral_min_withdraw_rub": "минимальную сумму вывода в рублях",
    }
    if key not in labels:
        await callback.answer("Неизвестная настройка.", show_alert=True)
        return
    await state.update_data(ref_admin_setting_key=key)
    await state.set_state(AdminReferralState.waiting_setting)
    await callback.message.edit_text(
        f"Введите {labels[key]}.\n"
        "Для курса укажите 0, чтобы отключить способ. Для отмены — /cancel.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ibtn("Назад", "down", callback_data="ref_admin")]
        ])
    )
    await callback.answer()


@router.message(AdminReferralState.waiting_setting)
async def referral_admin_setting_save(message: Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS:
        return
    raw = (message.text or "").strip().replace(",", ".")
    if raw in ("/cancel", "/start"):
        await state.clear()
        await message.answer(_referral_admin_text(), reply_markup=_referral_admin_kb())
        return
    data = await state.get_data()
    key = data.get("ref_admin_setting_key")
    try:
        value = float(raw)
        if value < 0 or (key == "referral_min_withdraw_rub" and value <= 0):
            raise ValueError
    except (TypeError, ValueError):
        await message.answer("Введите корректное положительное число. Для курса можно указать 0.")
        return
    db.set_setting(key, str(value))
    await state.clear()
    await message.answer("✅ Настройка сохранена.\n\n" + _referral_admin_text(), reply_markup=_referral_admin_kb())


@router.message(AdminReferralState.waiting_txid)
async def referral_admin_txid_save(message: Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS:
        return
    txid = (message.text or "").strip()
    if txid in ("/cancel", "/start"):
        await state.clear()
        await message.answer(_referral_admin_text(), reply_markup=_referral_admin_kb())
        return
    if len(txid) < 8:
        await message.answer("TXID слишком короткий. Пришлите хэш транзакции или /cancel.")
        return
    data = await state.get_data()
    request_id = int(data.get("ref_admin_withdrawal_id") or 0)
    updated = db.complete_withdrawal_request(request_id, message.from_user.id, txid) if request_id else None
    await state.clear()
    if not updated:
        await message.answer("Заявка уже обработана или не найдена.", reply_markup=_referral_admin_kb())
        return
    try:
        await bot.send_message(
            updated["user_id"],
            f"✅ Заявка #{request_id} выплачена: <b>{updated['payout_amount']:g} {updated['asset']}</b>.\n"
            f"Сеть: {updated['network']}\nTXID: <code>{html.escape(txid)}</code>"
        )
    except Exception:
        pass
    await message.answer(_withdrawal_admin_text(updated), reply_markup=_referral_admin_kb())


# ==================== ВЫБОР ТАРИФА ====================
@router.callback_query(F.data == "buy_access")
async def buy_access(callback: CallbackQuery, state: FSMContext):
    await state.update_data(promo_applied=None)
    await callback.message.edit_text(
        format_tariffs_catalog(callback.from_user.id),
        reply_markup=tariffs_kb(callback.from_user.id)
    )
    await callback.answer()

@router.callback_query(F.data.startswith("buy_tariff:"))
async def buy_tariff(callback: CallbackQuery, state: FSMContext):
    user = callback.from_user
    tariff_key = callback.data.split(":", 1)[1]
    tariff = db.get_tariff(tariff_key)
    if not tariff:
        await callback.answer("❌ Тариф не найден.", show_alert=True)
        return

    data = await state.get_data()
    promo_applied = data.get("promo_applied")
    _partner, price_rub, _usd, _stars = priced_tariff(user.id, tariff, promo_applied)

    await state.update_data(
        tariff_key=tariff_key,
        tariff_price=price_rub,
        tariff_name=tariff["name"],
        promo_code=promo_applied["code"] if promo_applied else None
    )

    videos, photos = get_tariff_content(tariff)
    text = (
        f"{format_tariff_card(tariff['name'], price_rub, videos, photos, tariff.get('key'))}\n\n"
        f"{tg_e('wallet')} <b>Способ оплаты</b>"
    )
    kb_buttons = [
        [ibtn("Картой | СБП", "wallet", callback_data="pay_platega")],
        [ibtn("Криптой", "cryptobot", callback_data="pay_crypto")],
        [ibtn("Telegram Stars", "gift", callback_data="pay_stars")],
    ]
    if not promo_applied:
        kb_buttons.append([ibtn("Ввести промокод", "tag", callback_data="enter_promo")])
    else:
        kb_buttons.append([ibtn("Промокод применён", "check", callback_data="noop")])
    kb_buttons.append([ibtn("Назад", "down", callback_data="buy_access")])

    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_buttons))
    await callback.answer()

@router.callback_query(F.data == "buy_tariff_back")
async def buy_tariff_back(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    tariff_key = data.get("tariff_key")
    if not tariff_key:
        await callback.message.edit_text("❌ Ошибка. Начните заново.", reply_markup=main_menu_kb(callback.from_user.id))
        await callback.answer()
        return
    tariff = db.get_tariff(tariff_key)
    promo_applied = data.get("promo_applied")
    _partner, price_rub, _usd, _stars = priced_tariff(callback.from_user.id, tariff, promo_applied)

    if tariff_key == TT_KEY:
        girl_id = data.get("tt_girl_id")
        girl = db.get_tt_girl(girl_id) if girl_id else None
        if girl:
            await callback.message.edit_text(
                format_tt_girl_page(girl, price_rub),
                reply_markup=_tt_pay_kb(promo_applied),
            )
        else:
            videos, photos = get_tariff_content(tariff)
            await callback.message.edit_text(
                f"{format_tariff_card(tariff['name'], price_rub, videos, photos, TT_KEY)}\n\n"
                f"{tg_e('wallet')} <b>Способ оплаты</b>",
                reply_markup=_tt_pay_kb(promo_applied),
            )
        await callback.answer()
        return

    videos, photos = get_tariff_content(tariff)
    text = (
        f"{format_tariff_card(tariff['name'], price_rub, videos, photos, tariff.get('key'))}\n\n"
        f"{tg_e('wallet')} <b>Способ оплаты</b>"
    )
    kb_buttons = [
        [ibtn("Картой | СБП", "wallet", callback_data="pay_platega")],
        [ibtn("Криптой", "cryptobot", callback_data="pay_crypto")],
        [ibtn("Telegram Stars", "gift", callback_data="pay_stars")],
    ]
    if not promo_applied:
        kb_buttons.append([ibtn("Ввести промокод", "tag", callback_data="enter_promo")])
    else:
        kb_buttons.append([ibtn("Промокод применён", "check", callback_data="noop")])
    kb_buttons.append([ibtn("Назад", "down", callback_data="buy_access")])

    await callback.message.edit_text(text, reply_markup=InlineKeyboardMarkup(inline_keyboard=kb_buttons))
    await callback.answer()

# ==================== ОПЛАТА CRYPTO ====================
@router.callback_query(F.data == "pay_crypto")
async def pay_crypto(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    tariff_key = data.get("tariff_key")
    tariff = db.get_tariff(tariff_key)
    if not tariff:
        await callback.answer("❌ Сначала выберите тариф.", show_alert=True)
        return

    _partner, _card, price_usd, _stars = priced_tariff(callback.from_user.id, tariff, data.get("promo_applied"))
    token = crypto_token_for_user(callback.from_user.id)
    await state.update_data(payment_method='crypto', amount=price_usd)

    inv = await create_crypto_invoice(price_usd, f"Оплата тарифа {tariff['name']}", token=token)
    if not inv:
        await callback.answer("❌ Ошибка создания счёта. Попробуйте позже.", show_alert=True)
        return

    payment_id = db.add_manual_payment(
        user_id=callback.from_user.id,
        tariff_key=tariff_key,
        photo_file_id=None,
        promo_code=data.get("promo_code"),
        discounted_price=data.get("tariff_price"),
        payment_method="crypto",
        crypto_amount=price_usd,
        invoice_id=inv["invoice_id"]
    )
    partner = db.get_user_partner(callback.from_user.id)
    if partner:
        db.cursor.execute("UPDATE manual_payments SET partner_id = ? WHERE id = ?", (partner["id"], payment_id))
        db.conn.commit()

    text = (
        f"{tg_e('cryptobot')} <b>Оплата Cryptobot</b>\n\n"
        f"Тариф: <b>{tariff['name']}</b>\n"
        f"Сумма: <code>${price_usd}</code>\n\n"
        f"<blockquote><b>Инструкция:</b>\n"
        f"1️⃣ Нажмите кнопку <b>\"Оплатить\"</b>\n"
        f"2️⃣ В @CryptoBot подтвердите перевод\n"
        f"3️⃣ После оплаты доступ выдастся <b>автоматически</b></blockquote>"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [ibtn("Оплатить", "cryptobot", url=inv["pay_url"])],
        [ibtn("Назад", "down", callback_data="buy_tariff_back")]
    ])
    await callback.message.edit_text(text, reply_markup=kb)
    await callback.answer()

# ==================== ОПЛАТА КАРТОЙ | СБП (PLATEGA, АВТО) ====================
def _fmt_minutes(seconds: int) -> str:
    seconds = max(0, int(seconds))
    m, sec = divmod(seconds, 60)
    return f"{m}:{sec:02d}"


def _platega_invoice_view(inv: dict, tariff_name: str):
    left = int(inv["expires_at"]) - int(time.time())
    method_title = PLATEGA_METHOD_TITLES.get(inv.get("method"), "Картой | СБП")
    amount = inv.get("amount") or 0
    amount_txt = str(int(amount)) if float(amount).is_integer() else str(amount)
    text = (
        f"{tg_e('wallet')} <b>Оплата: Картой | СБП</b>\n\n"
        f"Тариф: <b>{tariff_name}</b>\n"
        f"Способ: <b>{method_title}</b>\n"
        f"Сумма: <b>{amount_txt} ₽</b>\n\n"
        f"<blockquote><b>Инструкция:</b>\n"
        f"1️⃣ Нажмите кнопку <b>\"Оплатить\"</b>\n"
        f"2️⃣ Оплатите ровно <b>{amount_txt} ₽</b>\n"
        f"3️⃣ После оплаты доступ выдастся <b>автоматически</b></blockquote>\n\n"
        f"⏳ На оплату даётся <b>10 минут</b> (осталось ~{_fmt_minutes(left)})"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [ibtn("Оплатить", "wallet", url=inv["pay_url"])],
        [ibtn("Отменить счёт", "cross", callback_data=f"plg_cancel:{inv['id']}")],
        [ibtn("Назад", "down", callback_data="buy_tariff_back")],
    ])
    return text, kb


@router.callback_query(F.data == "pay_platega")
async def pay_platega(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    tariff_key = data.get("tariff_key")
    tariff = db.get_tariff(tariff_key) if tariff_key else None
    if not tariff or not data.get("tariff_price"):
        await callback.answer("❌ Сначала выберите тариф.", show_alert=True)
        return

    # Уже есть живой счёт — показываем его, новый не создаём
    active = db.get_active_platega_invoice(callback.from_user.id, int(time.time()))
    if active:
        t = db.get_tariff(active["tariff_key"])
        text, kb = _platega_invoice_view(active, t["name"] if t else active["tariff_key"])
        await callback.message.edit_text(text, reply_markup=kb)
        await callback.answer()
        return

    price = data.get("tariff_price")
    text = (
        f"{tg_e('wallet')} <b>Оплата: Картой | СБП</b>\n\n"
        f"Тариф: <b>{tariff['name']}</b>\n"
        f"Сумма: <b>{price} ₽</b>\n\n"
        f"Выберите способ оплаты. Доступ выдастся <b>автоматически</b> после оплаты."
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [ibtn("Картой", "wallet", callback_data="plg_m:card")],
        [ibtn("СБП", "wallet", callback_data="plg_m:sbp")],
        [ibtn("Назад", "down", callback_data="buy_tariff_back")],
    ])
    await callback.message.edit_text(text, reply_markup=kb)
    await callback.answer()


@router.callback_query(F.data.startswith("plg_m:"))
async def pay_platega_create(callback: CallbackQuery, state: FSMContext):
    method_key = callback.data.split(":", 1)[1]
    if method_key not in PLATEGA_METHODS:
        await callback.answer("❌ Неизвестный способ.", show_alert=True)
        return
    data = await state.get_data()
    tariff_key = data.get("tariff_key")
    price = data.get("tariff_price")
    tariff = db.get_tariff(tariff_key) if tariff_key else None
    if not tariff or not price:
        await callback.answer("❌ Сначала выберите тариф.", show_alert=True)
        return

    user_id = callback.from_user.id
    now = int(time.time())

    active = db.get_active_platega_invoice(user_id, now)
    if active:
        t = db.get_tariff(active["tariff_key"])
        text, kb = _platega_invoice_view(active, t["name"] if t else active["tariff_key"])
        await callback.message.edit_text(text, reply_markup=kb)
        await callback.answer()
        return

    recent = db.get_platega_recent_created(user_id, now - PLATEGA_LIMIT_WINDOW_SECONDS)
    if len(recent) >= PLATEGA_LIMIT_COUNT:
        wait = recent[0] + PLATEGA_LIMIT_WINDOW_SECONDS - now
        wait_min = max(1, (wait + 59) // 60)
        await callback.answer(
            f"⏳ Лимит: {PLATEGA_LIMIT_COUNT} счёта за 30 минут. Попробуйте через {wait_min} мин.",
            show_alert=True,
        )
        return

    await callback.answer("Создаю счёт…")
    try:
        me = await bot.get_me()
        return_url = f"https://t.me/{me.username}" if me.username else "https://t.me/"
    except Exception:
        return_url = "https://t.me/"

    inv = await platega_create_transaction(
        amount=price,
        method_key=method_key,
        description=f"Оплата тарифа {tariff['name']}",
        payload=f"{user_id}:{tariff_key}",
        return_url=return_url,
    )
    if not inv:
        await callback.message.answer("❌ Ошибка создания счёта. Попробуйте позже.")
        return

    payment_id = db.add_manual_payment(
        user_id=user_id,
        tariff_key=tariff_key,
        photo_file_id=None,
        promo_code=data.get("promo_code"),
        discounted_price=price,
        payment_method="platega",
        invoice_id=inv["transaction_id"],
    )
    partner = db.get_user_partner(user_id)
    if partner:
        db.cursor.execute("UPDATE manual_payments SET partner_id = ? WHERE id = ?", (partner["id"], payment_id))
        db.conn.commit()

    row_id = db.create_platega_invoice(
        user_id=user_id, tariff_key=tariff_key, amount=float(price), method=method_key,
        transaction_id=inv["transaction_id"], pay_url=inv["pay_url"], payment_id=payment_id,
        chat_id=callback.message.chat.id, message_id=callback.message.message_id,
        created_at=now, expires_at=now + PLATEGA_INVOICE_TTL_SECONDS,
    )
    row = db.get_platega_invoice(row_id)
    text, kb = _platega_invoice_view(row, tariff["name"])
    await callback.message.edit_text(text, reply_markup=kb)


@router.callback_query(F.data.startswith("plg_cancel:"))
async def pay_platega_cancel(callback: CallbackQuery, state: FSMContext):
    try:
        row_id = int(callback.data.split(":", 1)[1])
    except ValueError:
        await callback.answer()
        return
    inv = db.get_platega_invoice(row_id)
    if not inv or inv["user_id"] != callback.from_user.id:
        await callback.answer("❌ Счёт не найден.", show_alert=True)
        return
    if inv["status"] == "PAID":
        await callback.answer("Счёт уже оплачен.", show_alert=True)
        return
    if inv["status"] == "PENDING":
        # перед отменой проверим, вдруг уже оплачен
        st = await platega_get_status(inv["transaction_id"])
        if st == "CONFIRMED":
            await _platega_complete(inv)
            await callback.answer("Оплата уже получена!", show_alert=True)
            return
        db.set_platega_status(row_id, "CANCELLED")
        db.set_manual_payment_status(inv.get("payment_id"), "CANCELLED")
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [ibtn("Назад", "down", callback_data="buy_tariff_back")],
    ])
    await callback.message.edit_text(
        f"{tg_e('cross')} <b>Счёт отменён</b>\n\nВы можете выбрать способ оплаты заново.",
        reply_markup=kb,
    )
    await callback.answer()


async def _platega_complete(inv: dict):
    """Оплата подтверждена: выдаём доступ, уведомляем пользователя и админов."""
    db.set_platega_status(inv["id"], "PAID")
    db.set_manual_payment_status(inv.get("payment_id"), "APPROVED", only_pending=False)
    user_id = inv["user_id"]
    tariff_key = inv["tariff_key"]
    db.grant_purchase(user_id, tariff_key)
    payment_ref = f"manual:{inv.get('payment_id')}" if inv.get("payment_id") else f"platega:{inv.get('transaction_id')}"
    await _award_referral_commission(user_id, payment_ref, float(inv.get("amount") or 0), tariff_key)

    if inv.get("chat_id") and inv.get("message_id"):
        try:
            await bot.delete_message(inv["chat_id"], inv["message_id"])
        except Exception:
            pass
    await notify_purchase_access(
        user_id,
        tariff_key,
        f"{tg_e('check')} <b>Оплата найдена!</b>\n\nПлатёж Картой | СБП получен.",
    )
    for admin_id in ADMIN_IDS:
        try:
            await bot.send_message(
                admin_id,
                f"{tg_e('coin')} <b>Автооплата Картой | СБП!</b>\n\n"
                f"Пользователь: <code>{user_id}</code>\n"
                f"Тариф: {tariff_key}\n"
                f"Сумма: {inv.get('amount')} ₽\n"
                f"Transaction: {inv['transaction_id']}"
            )
        except Exception:
            pass


# ==================== ОПЛАТА STARS (АВТО) ====================
@router.callback_query(F.data == "pay_stars")
async def pay_stars(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    tariff_key = data.get("tariff_key")
    tariff = db.get_tariff(tariff_key)
    if not tariff:
        await callback.answer("❌ Сначала выберите тариф.", show_alert=True)
        return

    user_id = callback.from_user.id
    _partner, _card, _usd, base_stars = priced_tariff(user_id, tariff, data.get("promo_applied"))
    stars_user = stars_username_for_user(user_id).strip().lstrip("@")
    if base_stars <= 0 or not re.fullmatch(r"[A-Za-z0-9_]{5,32}", stars_user):
        await callback.answer("❌ Оплата звёздами сейчас недоступна.", show_alert=True)
        return

    stars_url = stars_url_for_user(user_id)
    try:
        target = urlsplit(stars_url)
        if target.scheme != "https" or target.netloc.lower() != "t.me" or target.path.strip("/").lower() != STARS_PROVIDER_BOT:
            stars_url = STARS_BOT_URL
    except ValueError:
        stars_url = STARS_BOT_URL

    payment = db.create_star_payment(user_id, tariff_key, base_stars, stars_user.lower(),
                                     amount_rub=_base_tariff_price_rub(user_id, tariff))
    if (payment["tariff_key"] != tariff_key or payment["unique_stars"] != base_stars
            or payment["recipient"] != stars_user.lower()):
        await callback.answer("У вас уже есть активный счёт Stars. Дождитесь окончания его срока.", show_alert=True)
        return

    remaining = max(1, (payment["deadline_ts"] - int(time.time()) + 59) // 60)
    text = (
        f"⭐ <b>Оплата Telegram Stars</b>\n\n"
        f"Тариф: <b>{html.escape(tariff['name'])}</b>\n"
        f"Цена: <b>{base_stars} ⭐</b>\n\n"
        f"<blockquote><b>Инструкция:</b>\n"
        f"1️⃣ Нажмите «Дешёвые звёзды».\n"
        f"2️⃣ Купите <b>{base_stars} звёзд</b> на аккаунт <b>@{html.escape(stars_user)}</b>.\n"
        f"3️⃣ После успешной оплаты доступ выдастся автоматически.</blockquote>\n\n"
        f"⚠️ Покупайте звёзды только через кнопку ниже для автоматического получения доступа.\n\n"
        f"⏳ На оплату даётся <b>{remaining} мин.</b>"
    )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [ibtn("Дешёвые Звёзды", "gift", url=stars_url)],
        [ibtn("Назад", "down", callback_data="buy_tariff_back")]
    ])
    await callback.message.edit_text(text, reply_markup=kb)
    await callback.answer()


# ==================== ПРОМОКОДЫ ====================
@router.callback_query(F.data == "enter_promo")
async def enter_promo(callback: CallbackQuery, state: FSMContext):
    await callback.message.edit_text(
        f"{tg_e('tag')} <b>Введите промокод</b>\n\n"
        "Напишите код в этом чате.\n"
        "Для отмены нажмите /cancel"
    )
    await state.set_state(UserPromoState.waiting_promo)
    await callback.answer()

@router.message(UserPromoState.waiting_promo)
async def process_promo(message: Message, state: FSMContext):
    if message.text in ("/cancel", "/start"):
        await state.clear()
        await message.answer("❌ Действие отменено.", reply_markup=main_menu_kb(message.from_user.id))
        return
    code = message.text.strip().upper()
    promo = db.get_promo(code)
    if not promo:
        await message.answer("❌ Промокод не найден. Попробуйте снова или /cancel")
        return
    if not promo["is_active"]:
        await message.answer("❌ Промокод неактивен.")
        return
    if promo["used"] >= promo["max_uses"]:
        await message.answer("❌ Промокод уже использован максимальное число раз.")
        return
    if db.is_promo_used_by_user(message.from_user.id, code):
        await message.answer("❌ Вы уже использовали этот промокод ранее.")
        return
    await state.update_data(promo_applied=promo)
    await state.set_state(None)
    data = await state.get_data()
    if data.get("tariff_key") == TT_KEY:
        tariff = db.get_tariff(TT_KEY)
        price_rub = int(tariff["price"] * (100 - promo["discount_percent"]) / 100) if tariff else 0
        girl = db.get_tt_girl(data.get("tt_girl_id")) if data.get("tt_girl_id") else None
        if girl:
            await message.answer(
                f"✅ Промокод <b>{code}</b> применён (−{promo['discount_percent']}%).\n\n"
                + format_tt_girl_page(girl, price_rub),
                reply_markup=_tt_pay_kb(promo),
            )
        else:
            videos, photos = get_tariff_content(tariff or {"key": TT_KEY})
            await message.answer(
                f"✅ Промокод <b>{code}</b> применён (−{promo['discount_percent']}%).\n\n"
                + format_tariff_card((tariff or {}).get("name", "ТТ Девушку"), price_rub, videos, photos, TT_KEY),
                reply_markup=_tt_pay_kb(promo),
            )
        return
    await message.answer(
        f"✅ Промокод <b>{code}</b> применён (скидка {promo['discount_percent']}%).\n\n"
        + format_tariffs_catalog(message.from_user.id, promo),
        reply_markup=tariffs_kb(message.from_user.id, promo)
    )

# ==================== РУЧНАЯ ОПЛАТА (ТОЛЬКО КАРТА) ====================
@router.callback_query(F.data == "send_screenshot")
async def send_screenshot(callback: CallbackQuery, state: FSMContext):
    user_id = callback.from_user.id
    if db.has_pending_payment(user_id):
        await callback.answer("⏳ Вы уже отправили скриншот. Ожидайте проверки администратора.", show_alert=True)
        return
    data = await state.get_data()
    if not data.get("tariff_key"):
        await callback.answer("❌ Сначала выберите тариф.", show_alert=True)
        return
    await callback.message.edit_text(
        "📷 <b>Отправьте скриншот перевода</b>\n\n"
        "Просто прикрепите фото в этот чат.\n"
        "Для отмены нажмите /cancel",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ibtn("Отмена", "cross", callback_data="go_main")]
        ])
    )
    await state.set_state(PaymentState.waiting_screenshot)
    await callback.answer()

@router.message(PaymentState.waiting_screenshot, F.photo)
async def process_screenshot(message: Message, state: FSMContext):
    user = message.from_user
    photo = message.photo[-1]
    data = await state.get_data()

    tariff_key = data.get("tariff_key")
    tariff_name = data.get("tariff_name", "Неизвестно")
    promo_code = data.get("promo_code")
    discounted_price = data.get("tariff_price")
    payment_method = data.get("payment_method", "card")
    amount = data.get("amount")

    if db.has_pending_payment(user.id):
        await state.clear()
        await message.answer(
            "⏳ Вы уже отправили скриншот. Ожидайте проверки администратора.",
            reply_markup=main_menu_kb(user.id)
        )
        return

    payment_id = db.add_manual_payment(
        user.id, tariff_key, photo.file_id, promo_code, discounted_price,
        payment_method,
        crypto_amount=amount if payment_method == 'crypto' else None,
        stars_amount=None
    )

    user_info = f"@{user.username}" if user.username else f"ID: {user.id}"
    method_text = f"💳 Метод: Картой\nСумма: {discounted_price} ₽"

    caption = (
        f"💰 <b>Новая заявка на оплату!</b>\n\n"
        f"Пользователь: {user_info}\n"
        f"ID: <code>{user.id}</code>\n"
        f"Тариф: <b>{tariff_name}</b>\n"
        f"{method_text}\n"
        f"Заявка #{payment_id}\n"
    )
    if promo_code:
        caption += f"Промокод: {promo_code}\n"

    for admin_id in ADMIN_IDS:
        try:
            await bot.send_photo(
                chat_id=admin_id,
                photo=photo.file_id,
                caption=caption,
                reply_markup=payment_admin_kb(payment_id)
            )
        except Exception as e:
            logger.error(f"Не удалось отправить скрин админу {admin_id}: {e}")

    await state.clear()
    await message.answer(
        "✅ <b>Скриншот отправлен на проверку!</b>\n\n"
        "Ожидайте подтверждения от администратора.\n"
        "Обычно проверка занимает несколько минут.",
        reply_markup=main_menu_kb(user.id)
    )

@router.message(PaymentState.waiting_screenshot)
async def wrong_screenshot(message: Message, state: FSMContext):
    await message.answer(
        "❌ Пожалуйста, отправьте именно <b>фото/скриншот</b> перевода.\n"
        "Для отмены нажмите /cancel"
    )

@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext):
    current_state = await state.get_state()
    if current_state is not None:
        await state.clear()
        await message.answer("❌ Действие отменено.", reply_markup=main_menu_kb(message.from_user.id))
    else:
        await message.answer("ℹ Нечего отменять.")

# ==================== АДМИН: ПОДТВЕРЖДЕНИЕ ОПЛАТЫ ====================
@router.callback_query(F.data.startswith("approve_pay:"))
async def approve_payment(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    payment_id = int(callback.data.split(":", 1)[1])
    payment = db.get_payment_by_id(payment_id)
    if not payment:
        await callback.answer("❌ Заявка не найдена.", show_alert=True)
        return
    if payment["status"] != "PENDING":
        await callback.answer(f"ℹ Заявка уже обработана: {payment['status']}", show_alert=True)
        return
    tariff_key = payment.get("tariff_key") or "caucasus"
    db.approve_payment(payment_id, callback.from_user.id)
    db.grant_purchase(payment["user_id"], tariff_key)
    await _award_referral_commission(
        payment["user_id"], f"manual:{payment_id}",
        float(payment.get("discounted_price") or 0), tariff_key
    )
    await notify_purchase_access(
        payment["user_id"],
        tariff_key,
        f"{tg_e('check')} <b>Ваш платёж подтверждён!</b>",
    )
    await callback.message.edit_caption(
        caption=(callback.message.caption or "") + "\n\n✅ <b>ПОДТВЕРЖДЕНО</b> админом",
        reply_markup=None
    )
    await callback.answer("✅ Оплата подтверждена.", show_alert=True)

@router.callback_query(F.data.startswith("reject_pay:"))
async def reject_payment(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    payment_id = int(callback.data.split(":", 1)[1])
    payment = db.get_payment_by_id(payment_id)
    if not payment:
        await callback.answer("❌ Заявка не найдена.", show_alert=True)
        return
    if payment["status"] != "PENDING":
        await callback.answer(f"ℹ Заявка уже обработана: {payment['status']}", show_alert=True)
        return
    db.reject_payment(payment_id, callback.from_user.id)
    try:
        await bot.send_message(
            payment["user_id"],
            f"{tg_e('cross')} <b>Ваш платёж отклонён.</b>\n\n"
            "Возможные причины:\n"
            "• Сумма перевода не совпадает\n"
            "• Скриншот нечитаемый или поддельный\n"
            "• Перевод не найден\n\n"
            "Если вы считаете, что произошла ошибка — обратитесь в поддержку.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [ibtn("Попробовать снова", "loading", callback_data="buy_access")],
                [ibtn("Поддержка", "profile", url=f"https://t.me/{SUPPORT_USERNAME}")]
            ])
        )
    except Exception as e:
        logger.error(f"Не удалось уведомить пользователя {payment['user_id']}: {e}")
    await callback.message.edit_caption(
        caption=(callback.message.caption or "") + "\n\n❌ <b>ОТКЛОНЕНО</b> админом",
        reply_markup=None
    )
    await callback.answer("❌ Оплата отклонена.", show_alert=True)

# ==================== ПОЛУЧЕНИЕ ССЫЛКИ ====================
async def _create_user_invite(user_id: int, tariff_key: str, now: datetime) -> Optional[str]:
    """Создаёт одноразовый инвайт, привязанный к конкретному Telegram user_id."""
    if db.is_link_used_for_tariff(user_id, tariff_key):
        return None
    channel_id = channel_id_for(tariff_key)
    if not channel_id:
        raise RuntimeError(f"Канал для тарифа {tariff_key} не настроен")

    expires_at = now + timedelta(seconds=LINK_EXPIRE_SECONDS)
    # Join request нужен для анти-абуза: чужой пользователь не будет допущен.
    link = await bot.create_chat_invite_link(
        chat_id=channel_id,
        creates_join_request=True,
        expire_date=expires_at,
    )
    db.add_link_history(user_id, tariff_key, link.invite_link, expires_at)
    db.save_invite_link(
        link.invite_link,
        channel_id,
        tariff_key,
        user_id,
        intended_user_id=user_id,
    )
    return link.invite_link


async def send_bundle_links(user_id: int, fallback_callback: Optional[CallbackQuery] = None) -> bool:
    """Выдаёт покупателю все ссылки на bundle. Уже выданные ссылки не пересоздаёт."""
    if not db.has_tariff(user_id, BUNDLE_KEY):
        if fallback_callback:
            await fallback_callback.answer("❌ У вас нет оплаченного тарифа «Все сразу».", show_alert=True)
        else:
            await bot.send_message(user_id, "❌ У вас нет оплаченного тарифа «Все сразу».")
        return False
    missing_keys = [k for k in BUNDLE_KEYS if not db.is_link_used_for_tariff(user_id, k)]
    if not missing_keys:
        if fallback_callback:
            await fallback_callback.answer("❌ Все ссылки уже были выданы.", show_alert=True)
        return False

    # Один антифлуд-кулдаун на весь пакет, а не по одной ссылке на канал.
    last = db.get_last_link_time(user_id)
    now = datetime.now()
    if last and (now - last).total_seconds() < LINK_COOLDOWN_SECONDS:
        wait = int(LINK_COOLDOWN_SECONDS - (now - last).total_seconds())
        if fallback_callback:
            await fallback_callback.answer(f"⏳ Подождите ещё {wait} сек.", show_alert=True)
        return False

    created = []
    failed = []
    for key in missing_keys:
        try:
            link = await _create_user_invite(user_id, key, now)
            if link:
                created.append((key, link))
        except Exception as e:
            failed.append((key, str(e)))
            logger.exception("Ошибка создания bundle invite: %s", key)

    if not created:
        text = "❌ Не удалось создать ссылки. Обратитесь в поддержку."
        if fallback_callback:
            await fallback_callback.answer(text, show_alert=True)
        return False

    lines = ["🔗 <b>Ваши ссылки на все каналы</b>", "", "Одноразовые ссылки — каждая привязана к вашему Telegram ID.", ""]
    for key, link in created:
        lines.append(f"{TARIFF_SHORT.get(key, key)}: {link}")
    if failed:
        lines += ["", "⚠️ Не удалось создать: " + ", ".join(TARIFF_SHORT.get(k, k) for k, _ in failed),
                  "Попробуйте получить недостающие ссылки позже."]
    lines += ["", "После заявки на вход бот проверит пользователя и сразу погасит использованную ссылку."]

    if fallback_callback:
        await fallback_callback.message.edit_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ibtn("В меню", "home", callback_data="go_main")]
        ]))
        await fallback_callback.answer("✅ Ссылки созданы")
    else:
        await bot.send_message(user_id, "\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ibtn("В меню", "home", callback_data="go_main")]
        ]))
    return True


async def notify_purchase_access(user_id: int, tariff_key: str, prefix: str) -> None:
    """После оплаты сразу выдаёт bundle-ссылки; одиночный тариф оставляет кнопку выдачи."""
    if tariff_key == BUNDLE_KEY:
        try:
            await bot.send_message(user_id, f"{prefix}\n\nСоздаю одноразовые ссылки на все 6 каналов…")
            await send_bundle_links(user_id)
        except Exception as e:
            logger.exception("Не удалось выдать bundle-ссылки пользователю %s", user_id)
            try:
                await bot.send_message(
                    user_id,
                    f"❌ Не удалось автоматически создать ссылки: {e}\n\nОткройте кнопку ниже.",
                    reply_markup=access_kb(tariff_key),
                )
            except Exception:
                pass
        return

    try:
        await bot.send_message(user_id, f"{prefix}\n\nНажмите кнопку ниже, чтобы получить одноразовую ссылку.",
                               reply_markup=access_kb(tariff_key))
    except Exception as e:
        logger.error("Не удалось уведомить пользователя %s: %s", user_id, e)


@router.callback_query(F.data == "get_bundle_links")
async def get_bundle_links(callback: CallbackQuery):
    await send_bundle_links(callback.from_user.id, callback)


@router.callback_query(F.data.startswith("get_link_for:"))
async def get_link_for(callback: CallbackQuery):
    tariff_key = callback.data.split(":", 1)[1]
    if tariff_key == BUNDLE_KEY:
        await send_bundle_links(callback.from_user.id, callback)
        return
    await send_link(callback, callback.from_user.id, tariff_key)
    await callback.answer()

async def send_link(callback: CallbackQuery, user_id: int, tariff_key: str):
    if not db.has_tariff(user_id, tariff_key):
        await callback.answer("❌ У вас нет оплаченного доступа к этому каналу.", show_alert=True)
        return
    if db.is_link_used_for_tariff(user_id, tariff_key):
        await callback.answer("❌ Ссылка на этот канал уже выдана! Обратитесь в поддержку.", show_alert=True)
        return
    channel_id = channel_id_for(tariff_key)
    if not channel_id:
        await callback.answer("❌ Канал не найден. Админ ещё не указал ID канала.", show_alert=True)
        return
    last = db.get_last_link_time(user_id)
    now = datetime.now()
    if last and (now - last).total_seconds() < LINK_COOLDOWN_SECONDS:
        wait = int(LINK_COOLDOWN_SECONDS - (now - last).total_seconds())
        await callback.answer(f"⏳ Подождите ещё {wait} сек.", show_alert=True)
        return
    try:
        link = await _create_user_invite(user_id, tariff_key, now)
        if not link:
            await callback.answer("❌ Ссылка уже была выдана.", show_alert=True)
            return
        tariff = db.get_tariff(tariff_key)
        name = tariff["name"] if tariff else "канал"
        await callback.message.edit_text(
            f"🔗 <b>Ваша ссылка на {name}:</b>\n{link}\n\n"
            f"⏳ Действительна 5 часов. Заявка на вход будет проверена автоматически; ссылка одноразовая.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [ibtn("В меню", "home", callback_data="go_main")]
            ])
        )
    except Exception as e:
        logger.exception("Ошибка создания ссылки")
        await callback.answer(f"❌ Ошибка: {e}", show_alert=True)

# ==================== ОТЗЫВЫ ====================
@router.callback_query(F.data == "leave_review")
async def leave_review(callback: CallbackQuery, state: FSMContext):
    user = callback.from_user
    if not db.has_any_tariff(user.id):
        await callback.answer("⭐ Отзывы могут оставлять только покупатели приватки.", show_alert=True)
        return
    if db.has_pending_review(user.id):
        await callback.answer("⏳ Ваш предыдущий отзыв ещё на проверке у администратора.", show_alert=True)
        return
    await state.set_state(ReviewState.waiting_mode)
    await callback.message.edit_text(
        "⭐ <b>Оставить отзыв</b>\n\n"
        "Как опубликовать отзыв в канале?\n\n"
        "🕶 <b>Анонимно</b> — отзыв выйдет от имени бота, без вашего имени.\n"
        "👤 <b>Не анонимно</b> — ваше сообщение будет переслано в канал (видно авторство).",
        reply_markup=review_mode_kb()
    )
    await callback.answer()

@router.callback_query(F.data.startswith("review_mode:"), ReviewState.waiting_mode)
async def review_mode(callback: CallbackQuery, state: FSMContext):
    mode = callback.data.split(":", 1)[1]
    is_anon = (mode == "anon")
    await state.update_data(is_anon=is_anon)
    await state.set_state(ReviewState.waiting_content)
    await callback.message.edit_text(
        "✍️ <b>Напишите ваш отзыв</b>\n\n"
        "Можно прикрепить одно фото (скрин).\n"
        "Отзыв будет опубликован в канале после проверки администратором.\n\n"
        "Для отмены: /cancel",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ibtn("Отмена", "cross", callback_data="go_main")]
        ])
    )
    await callback.answer()

@router.message(ReviewState.waiting_content)
async def process_review(message: Message, state: FSMContext):
    if message.text == "/cancel":
        await state.clear()
        await message.answer("❌ Отзыв отменён.", reply_markup=main_menu_kb(message.from_user.id))
        return
    text = (message.text or message.caption or "").strip()
    photo_id = message.photo[-1].file_id if message.photo else None
    if not text and not photo_id:
        await message.answer(
            "❌ Отправьте текст отзыва (можно с одним фото).\n"
            "Для отмены нажмите /cancel"
        )
        return
    user = message.from_user
    if db.has_pending_review(user.id):
        await state.clear()
        await message.answer(
            "⏳ Ваш предыдущий отзыв ещё на проверке.",
            reply_markup=main_menu_kb(user.id)
        )
        return
    data = await state.get_data()
    is_anon = data.get("is_anon", True)
    review_id = db.add_review(
        user_id=user.id,
        username=user.username or user.full_name,
        text=text,
        is_anonymous=is_anon,
        photo_file_id=photo_id,
        from_chat_id=message.chat.id,
        message_id=message.message_id
    )
    admin_text = (
        f"⭐ <b>Новый отзыв на модерацию!</b>\n\n"
        f"От: @{user.username or '—'} (ID: <code>{user.id}</code>)\n"
        f"Тип: {'🕶 анонимный' if is_anon else '👤 с пересылкой'}\n"
        f"Отзыв #{review_id}\n\n"
        f"{text}"
    )
    for admin_id in ADMIN_IDS:
        try:
            if photo_id:
                await bot.send_photo(admin_id, photo=photo_id, caption=admin_text, reply_markup=review_admin_kb(review_id))
            else:
                await bot.send_message(admin_id, admin_text, reply_markup=review_admin_kb(review_id))
        except Exception as e:
            logger.error(f"Не удалось отправить отзыв админу {admin_id}: {e}")
    await state.clear()
    await message.answer(
        "✅ <b>Отзыв отправлен на модерацию!</b>\n\n"
        "После проверки администратором он появится в канале.",
        reply_markup=main_menu_kb(user.id)
    )

async def _edit_admin_review_message(callback: CallbackQuery, suffix: str):
    try:
        if callback.message.photo:
            await callback.message.edit_caption(
                caption=(callback.message.caption or "") + suffix,
                reply_markup=None
            )
        else:
            await callback.message.edit_text(
                (callback.message.text or "") + suffix,
                reply_markup=None
            )
    except Exception as e:
        logger.error(f"Не удалось отредактировать сообщение модерации: {e}")

@router.callback_query(F.data.startswith("approve_rev:"))
async def approve_review_cb(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    review_id = int(callback.data.split(":", 1)[1])
    review = db.get_review(review_id)
    if not review:
        await callback.answer("❌ Отзыв не найден.", show_alert=True)
        return
    if review["status"] != "PENDING":
        await callback.answer(f"ℹ Отзыв уже обработан: {review['status']}", show_alert=True)
        return
    try:
        if review["is_anonymous"]:
            post_text = f"💬 <b>Отзыв покупателя:</b>\n\n{review['text']}"
            if review["photo_file_id"]:
                await bot.send_photo(MAIN_CHANNEL_ID, photo=review["photo_file_id"], caption=post_text)
            else:
                await bot.send_message(MAIN_CHANNEL_ID, post_text)
        else:
            try:
                await bot.forward_message(MAIN_CHANNEL_ID, review["from_chat_id"], review["message_id"])
            except Exception:
                author = f"@{review['username']}" if review["username"] else "покупатель"
                post_text = f"💬 <b>Отзыв от {author}:</b>\n\n{review['text']}"
                if review["photo_file_id"]:
                    await bot.send_photo(MAIN_CHANNEL_ID, photo=review["photo_file_id"], caption=post_text)
                else:
                    await bot.send_message(MAIN_CHANNEL_ID, post_text)
    except Exception as e:
        logger.exception("Ошибка публикации отзыва в канал")
        await callback.answer(f"❌ Ошибка публикации в канал: {e}", show_alert=True)
        return
    db.approve_review(review_id, callback.from_user.id)
    try:
        await bot.send_message(
            review["user_id"],
            "✅ <b>Ваш отзыв одобрен и опубликован в канале!</b>\n\nСпасибо за обратную связь 🙏",
            reply_markup=main_menu_kb(review["user_id"])
        )
    except Exception as e:
        logger.error(f"Не удалось уведомить пользователя {review['user_id']}: {e}")
    await _edit_admin_review_message(callback, "\n\n✅ <b>ОДОБРЕН</b> и опубликован в канале")
    await callback.answer("✅ Отзыв опубликован.", show_alert=True)

@router.callback_query(F.data.startswith("reject_rev:"))
async def reject_review_cb(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    review_id = int(callback.data.split(":", 1)[1])
    review = db.get_review(review_id)
    if not review:
        await callback.answer("❌ Отзыв не найден.", show_alert=True)
        return
    if review["status"] != "PENDING":
        await callback.answer(f"ℹ Отзыв уже обработан: {review['status']}", show_alert=True)
        return
    db.reject_review(review_id, callback.from_user.id)
    try:
        await bot.send_message(
            review["user_id"],
            "❌ <b>Ваш отзыв не прошёл модерацию.</b>\n\n"
            "Вы можете оставить новый отзыв через главное меню.",
            reply_markup=main_menu_kb(review["user_id"])
        )
    except Exception as e:
        logger.error(f"Не удалось уведомить пользователя {review['user_id']}: {e}")
    await _edit_admin_review_message(callback, "\n\n❌ <b>ОТКЛОНЁН</b> админом")
    await callback.answer("❌ Отзыв отклонён.", show_alert=True)

# ==================== АДМИН ====================
@router.message(Command("tell"))
async def cmd_tell(message: Message):
    if message.from_user.id not in ADMIN_IDS:
        return
    parts = message.text.split(maxsplit=2)
    if len(parts) < 3:
        await message.answer(
            "ℹ Использование: <code>/tell &lt;user_id&gt; &lt;текст&gt;</code>"
        )
        return
    try:
        target_id = int(parts[1])
    except ValueError:
        await message.answer("❌ ID должен быть числом.")
        return
    text = apply_pe(parts[2])
    try:
        await bot.send_message(target_id, text)
        await message.answer(f"✅ Сообщение отправлено пользователю <code>{target_id}</code>")
    except Exception as e:
        await message.answer(f"❌ Не удалось отправить: {e}")

@router.message(Command("getdb"))
async def cmd_getdb(message: Message):
    if message.from_user.id not in ADMIN_IDS:
        return
    db_path = "bot.db"
    if not os.path.exists(db_path):
        await message.answer("❌ Файл bot.db не найден.")
        return
    await message.answer_document(
        document=FSInputFile(db_path),
        caption="📦 База данных бота"
    )

def _next_review_slot() -> datetime:
    settings = db.get_review_schedule()
    hours = max(1, int(settings.get("interval_hours") or 24))
    last_queued = db.get_last_queued_at()
    now = datetime.now()
    if last_queued and last_queued > now:
        return last_queued + timedelta(hours=hours)
    return now + timedelta(minutes=5)


async def _publish_scheduled_review(item: dict) -> bool:
    text = apply_pe((item.get("text") or "").strip())
    photo_id = item.get("photo_file_id")
    post_text = f"💬 <b>Отзыв покупателя:</b>\n\n{text}" if text else "💬 <b>Отзыв покупателя</b>"
    try:
        if photo_id:
            await bot.send_photo(MAIN_CHANNEL_ID, photo=photo_id, caption=post_text[:1024])
        else:
            await bot.send_message(MAIN_CHANNEL_ID, post_text)
        db.mark_scheduled_review_posted(item["id"])
        logger.info(f"Scheduled review #{item['id']} posted")
        return True
    except Exception as e:
        logger.error(f"Failed to post scheduled review #{item.get('id')}: {e}")
        return False


async def scheduled_reviews_worker():
    await asyncio.sleep(8)
    while True:
        try:
            settings = db.get_review_schedule()
            if settings.get("enabled"):
                item = db.get_due_scheduled_review()
                if item:
                    ok = await _publish_scheduled_review(item)
                    if not ok:
                        for admin_id in ADMIN_IDS:
                            try:
                                await bot.send_message(
                                    admin_id,
                                    f"❌ Не смог запостить отзыв #{item['id']} в канал. "
                                    f"Проверь права бота в канале отзывов."
                                )
                            except Exception:
                                pass
                        await asyncio.sleep(120)
        except Exception as e:
            logger.error(f"scheduled_reviews_worker error: {e}")
        await asyncio.sleep(30)


@router.callback_query(F.data == "admin_sched_reviews")
async def admin_sched_reviews(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    await state.clear()
    await callback.message.edit_text(schedule_reviews_text(), reply_markup=schedule_reviews_kb())
    await callback.answer()


@router.callback_query(F.data == "sched_toggle")
async def sched_toggle(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    settings = db.get_review_schedule()
    new_state = not bool(settings.get("enabled"))
    db.set_review_schedule_enabled(new_state)
    await callback.message.edit_text(schedule_reviews_text(), reply_markup=schedule_reviews_kb())
    await callback.answer("▶️ Автопост включён" if new_state else "⏸ Автопост выключен")


@router.callback_query(F.data == "sched_interval")
async def sched_interval(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    await callback.message.edit_text(
        "⏱ <b>Как часто постить отзывы?</b>\n\n"
        "После смены интервала очередь пересчитается с текущего момента.",
        reply_markup=schedule_interval_kb()
    )
    await callback.answer()


@router.callback_query(F.data.startswith("sched_int:"))
async def sched_int_set(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    hours = int(callback.data.split(":", 1)[1])
    db.set_review_interval_hours(hours)
    db.rebuild_queued_schedule(datetime.now() + timedelta(minutes=5))
    await callback.message.edit_text(schedule_reviews_text(), reply_markup=schedule_reviews_kb())
    await callback.answer(f"Интервал: {_fmt_interval(hours)}")


@router.callback_query(F.data == "sched_int_custom")
async def sched_int_custom(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    await state.set_state(AdminScheduleReviewState.waiting_custom_interval)
    await callback.message.edit_text(
        "✏️ <b>Свой интервал</b>\n\n"
        "Напиши число и единицу, например:\n"
        "<code>8ч</code> · <code>2д</code> · <code>1н</code>\n\n"
        "Или просто число часов: <code>36</code>",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ibtn("Отмена", "cross", callback_data="admin_sched_reviews")]
        ])
    )
    await callback.answer()


@router.message(AdminScheduleReviewState.waiting_custom_interval)
async def sched_int_custom_process(message: Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS:
        return
    raw = (message.text or "").strip().lower().replace(" ", "")
    if raw in ("/cancel", "/start"):
        await state.clear()
        await message.answer(schedule_reviews_text(), reply_markup=schedule_reviews_kb())
        return
    hours = None
    try:
        if raw.endswith("н") or raw.endswith("нед") or raw.endswith("недели"):
            num = int("".join(ch for ch in raw if ch.isdigit()) or "0")
            hours = num * 168
        elif raw.endswith("д") or raw.endswith("день") or raw.endswith("дня") or raw.endswith("дней"):
            num = int("".join(ch for ch in raw if ch.isdigit()) or "0")
            hours = num * 24
        elif raw.endswith("ч") or raw.endswith("час") or raw.endswith("часа") or raw.endswith("часов"):
            num = int("".join(ch for ch in raw if ch.isdigit()) or "0")
            hours = num
        else:
            hours = int(raw)
    except ValueError:
        hours = None
    if not hours or hours < 1:
        await message.answer("❌ Не понял. Пример: <code>8ч</code>, <code>2д</code>, <code>1н</code>")
        return
    db.set_review_interval_hours(hours)
    db.rebuild_queued_schedule(datetime.now() + timedelta(minutes=5))
    await state.clear()
    await message.answer(schedule_reviews_text(), reply_markup=schedule_reviews_kb())


@router.callback_query(F.data == "sched_add")
async def sched_add(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    await state.set_state(AdminScheduleReviewState.waiting_content)
    await callback.message.edit_text(
        "➕ <b>Кидай отзывы один за другим</b>\n\n"
        "• Текст — один отзыв\n"
        "• Фото + подпись — отзыв с картинкой\n"
        "• Можно сразу пачкой сообщений\n\n"
        "Когда закончишь — нажми «Готово».",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ibtn("Готово", "check", callback_data="admin_sched_reviews")],
            [ibtn("Отмена", "cross", callback_data="admin_sched_reviews")],
        ])
    )
    await callback.answer()


@router.message(AdminScheduleReviewState.waiting_content)
async def sched_add_process(message: Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS:
        return
    if (message.text or "") in ("/cancel", "/start"):
        await state.clear()
        await message.answer(schedule_reviews_text(), reply_markup=schedule_reviews_kb())
        return
    text = (message.text or message.caption or "").strip()
    photo_id = message.photo[-1].file_id if message.photo else None
    if not text and not photo_id:
        await message.answer("❌ Нужен текст или фото с подписью.")
        return
    slot = _next_review_slot()
    rid = db.add_scheduled_review(text, photo_id, slot, message.from_user.id)
    queued = db.count_queued_reviews()
    await message.answer(
        f"✅ Отзыв #{rid} в очереди на <b>{_fmt_dt(slot)}</b>\n"
        f"Всего в очереди: <b>{queued}</b>\n\n"
        "Кидай следующий или нажми «Готово».",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ibtn("Готово", "check", callback_data="admin_sched_reviews")],
            [ibtn("Очередь", "file", callback_data="sched_list")],
        ])
    )


@router.callback_query(F.data == "sched_list")
async def sched_list(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    items = db.get_queued_reviews(limit=10)
    if not items:
        text = "📋 <b>Очередь пустая.</b>\nДобавь заготовки — бот разложит их по времени."
        kb = InlineKeyboardMarkup(inline_keyboard=[
            [ibtn("Добавить", "add_text", callback_data="sched_add")],
            [ibtn("Назад", "down", callback_data="admin_sched_reviews")],
        ])
        await callback.message.edit_text(text, reply_markup=kb)
        await callback.answer()
        return
    lines = [f"📋 <b>Очередь ({db.count_queued_reviews()})</b>\n"]
    buttons = []
    for item in items:
        preview = (item.get("text") or "📷 фото").replace("\n", " ")
        if len(preview) > 42:
            preview = preview[:42] + "…"
        lines.append(f"#{item['id']} · {_fmt_dt(item['scheduled_at'])} — {preview}")
        buttons.append([InlineKeyboardButton(
            text=f"🗑 #{item['id']}",
            callback_data=f"sched_del:{item['id']}"
        )])
    buttons.append([ibtn("Назад", "down", callback_data="admin_sched_reviews")])
    await callback.message.edit_text("\n".join(lines), reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))
    await callback.answer()


@router.callback_query(F.data.startswith("sched_del:"))
async def sched_del(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    rid = int(callback.data.split(":", 1)[1])
    db.delete_scheduled_review(rid)
    await callback.answer(f"Удалил #{rid}")
    items = db.get_queued_reviews(limit=10)
    if not items:
        await callback.message.edit_text(
            "📋 <b>Очередь пустая.</b>",
            reply_markup=schedule_reviews_kb()
        )
        return
    # reuse list renderer
    callback.data = "sched_list"
    await sched_list(callback)


@router.callback_query(F.data == "sched_clear")
async def sched_clear(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [ibtn("Да, очистить", "trash", callback_data="sched_clear_yes")],
        [ibtn("Нет", "down", callback_data="admin_sched_reviews")],
    ])
    await callback.message.edit_text(
        f"🗑 Удалить все <b>{db.count_queued_reviews()}</b> отзывов из очереди?",
        reply_markup=kb
    )
    await callback.answer()


@router.callback_query(F.data == "sched_clear_yes")
async def sched_clear_yes(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    db.clear_queued_reviews()
    await callback.message.edit_text(schedule_reviews_text(), reply_markup=schedule_reviews_kb())
    await callback.answer("Очередь очищена")


@router.callback_query(F.data == "sched_post_now")
async def sched_post_now(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    item = db.get_next_queued_review()
    if not item:
        await callback.answer("Очередь пустая.", show_alert=True)
        return
    ok = await _publish_scheduled_review(item)
    if ok:
        await callback.message.edit_text(schedule_reviews_text(), reply_markup=schedule_reviews_kb())
        await callback.answer("✅ Опубликован")
    else:
        await callback.answer("❌ Не смог запостить. Проверь права бота в канале.", show_alert=True)

@router.callback_query(F.data == "admin_broadcast")
async def admin_broadcast(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    await callback.message.edit_text(
        f"{tg_e('megaphone')} <b>Режим рассылки</b>\n\n"
        "Отправьте сообщение (текст, фото, видео, гиф или документ).\n\n"
        "Прем-эмодзи: вставь из Telegram или шорткод "
        "<code>:heart:</code> <code>:fire:</code> <code>:gift:</code>\n"
        "Список: кнопка «Прем эмодзи» в админке.\n\n"
        "Для отмены: /cancel",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ibtn("Отмена", "cross", callback_data="go_main")]
        ])
    )
    await state.set_state(BroadcastState.waiting_content)
    await callback.answer()

@router.message(BroadcastState.waiting_content)
async def process_broadcast_content(message: Message, state: FSMContext):
    if message.text == "/cancel":
        await state.clear()
        await message.answer("❌ Рассылка отменена.", reply_markup=admin_kb())
        return
    await state.update_data(broadcast_message=message)
    try:
        await deliver_message_with_pe(message, message.chat.id, reply_markup=broadcast_confirm_kb())
    except Exception as e:
        await message.answer(f"❌ Ошибка предпросмотра: {e}")
        return
    await state.set_state(BroadcastState.waiting_confirm)

@router.callback_query(F.data == "broadcast_cancel", BroadcastState.waiting_confirm)
async def broadcast_cancel(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text("❌ Рассылка отменена.", reply_markup=admin_kb())
    await callback.answer()

@router.callback_query(F.data == "broadcast_send", BroadcastState.waiting_confirm)
async def broadcast_send(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    data = await state.get_data()
    msg_to_broadcast = data.get("broadcast_message")
    if not msg_to_broadcast:
        await callback.answer("❌ Данные рассылки утеряны.", show_alert=True)
        return
    if not db.is_broadcast_enabled():
        await callback.message.edit_text("⛔ Рассылка отключена.", reply_markup=admin_kb())
        await state.clear()
        return

    user_ids = db.get_all_user_ids()
    sent = 0
    failed = 0
    for uid in user_ids:
        try:
            await deliver_message_with_pe(msg_to_broadcast, uid)
            sent += 1
            await asyncio.sleep(0.05)
        except Exception:
            failed += 1
    await state.clear()
    await callback.message.edit_text(
        f"✅ <b>Рассылка завершена!</b>\n\n"
        f"📤 Отправлено: {sent}\n"
        f"❌ Не удалось: {failed}",
        reply_markup=admin_kb()
    )
    await callback.answer("Готово!")

@router.callback_query(F.data == "admin_toggle_broadcast")
async def admin_toggle_broadcast(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    current = db.is_broadcast_enabled()
    db.toggle_broadcast(not current)
    status = "включена" if not current else "отключена"
    await callback.answer(f"📢 Рассылка {status}.", show_alert=True)

@router.callback_query(F.data == "admin_setprice")
async def admin_setprice(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    tariffs = db.get_tariffs()
    tariffs = sorted(tariffs, key=_tariff_sort_key)
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text=f"{t['name']} · {t['price']}₽ · ${t.get('price_usd') or 0} · {t.get('price_stars') or 0}⭐",
            callback_data=f"setprice_tariff:{t['key']}"
        )]
        for t in tariffs
    ] + [[ibtn("Назад", "down", callback_data="go_admin")]])
    await callback.message.edit_text(
        f"{tg_e('coin')} <b>Цены тарифов</b>\n\n"
        "Карта ₽ · крипта $ · Stars ⭐ — выбирай тариф, потом поле.",
        reply_markup=kb
    )
    await callback.answer()

@router.callback_query(F.data == "go_admin")
async def go_admin(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    await callback.message.edit_text(f"{tg_e('settings')} <b>Админ-панель</b>", reply_markup=admin_kb())
    await callback.answer()


def _admin_link_channels_kb():
    keys = list(BUNDLE_KEYS) + ([TT_KEY] if channel_id_for(TT_KEY) else [])
    rows = [[ibtn("Все 6 каналов сразу", "box", callback_data="admin_link_all")]]
    rows.extend(
        [InlineKeyboardButton(text=TARIFF_SHORT.get(key, key), callback_data=f"admin_link_ch:{key}")]
        for key in keys
    )
    rows.append([ibtn("Назад", "down", callback_data="go_admin")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data == "admin_makelink")
async def admin_makelink(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    await state.clear()
    await callback.message.edit_text(
        "🔗 <b>Одноразовая ссылка</b>\n\n"
        "Без срока. Срабатывает на <b>1 вход</b>.\n"
        "После входа Telegram сам гасит ссылку — второй раз не зайти.\n\n"
        "Выбери канал:",
        reply_markup=_admin_link_channels_kb()
    )
    await callback.answer()


@router.callback_query(F.data == "admin_link_all")
async def admin_link_all(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return

    links = {}
    failed = []
    now = datetime.now()
    for key in BUNDLE_KEYS:
        channel_id = channel_id_for(key)
        if not channel_id:
            failed.append((key, "канал не настроен"))
            continue
        try:
            link = await bot.create_chat_invite_link(
                chat_id=channel_id,
                member_limit=1,
                creates_join_request=False,
                expire_date=now + timedelta(seconds=LINK_EXPIRE_SECONDS),
            )
            links[key] = link.invite_link
            db.save_invite_link(link.invite_link, channel_id, key, callback.from_user.id)
        except Exception as e:
            failed.append((key, str(e)))
            logger.exception("admin create all invite failed: %s", key)

    if not links:
        await callback.answer("❌ Не удалось создать ни одной ссылки.", show_alert=True)
        return

    await state.update_data(admin_links=links, admin_link_keys=list(links.keys()), admin_link=None, admin_link_key=None)
    lines = ["🔗 <b>Ссылки на все каналы созданы</b>", "", "Лимит каждой ссылки: <b>1 человек</b>", "Срок: <b>5 часов</b>", ""]
    for key, link in links.items():
        lines.append(f"{TARIFF_SHORT.get(key, key)}: <code>{link}</code>")
    if failed:
        lines += ["", "⚠️ Не созданы: " + ", ".join(TARIFF_SHORT.get(k, k) for k, _ in failed)]

    await callback.message.edit_text(
        "\n".join(lines),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ibtn("Отправить все юзеру по ID", "send", callback_data="admin_link_send")],
            [ibtn("Создать ещё все", "box", callback_data="admin_link_all")],
            [ibtn("Админка", "settings", callback_data="go_admin")],
        ])
    )
    await callback.answer("✅ Созданы все ссылки")


@router.callback_query(F.data.startswith("admin_link_ch:"))
async def admin_link_ch(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    key = callback.data.split(":", 1)[1]
    channel_id = channel_id_for(key)
    if not channel_id:
        await callback.answer("❌ Канал не найден.", show_alert=True)
        return
    try:
        link = await bot.create_chat_invite_link(
            chat_id=channel_id,
            member_limit=1,
            creates_join_request=False,
            expire_date=datetime.now() + timedelta(seconds=LINK_EXPIRE_SECONDS),
        )
    except Exception as e:
        logger.exception("admin create invite failed")
        await callback.answer(f"❌ Не смог создать: {e}", show_alert=True)
        return
    db.save_invite_link(link.invite_link, channel_id, key, callback.from_user.id)

    name = TARIFF_SHORT.get(key) or key
    await state.update_data(
        admin_link=link.invite_link,
        admin_link_key=key,
        admin_links=None,
        admin_link_keys=None,
    )
    await callback.message.edit_text(
        f"🔗 <b>{name}</b>\n\n"
        f"<code>{link.invite_link}</code>\n\n"
        f"Лимит: <b>1 человек</b>\n"
        f"Срок: <b>пока не зайдут</b>\n"
        f"После входа ссылка умирает.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ibtn("Отправить юзеру по ID", "send", callback_data="admin_link_send")],
            [ibtn("Ещё ссылка", "link", callback_data="admin_makelink")],
            [ibtn("Админка", "settings", callback_data="go_admin")],
        ])
    )
    await callback.answer("✅ Ссылка создана")


@router.callback_query(F.data == "admin_link_send")
async def admin_link_send(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    data = await state.get_data()
    has_single = bool(data.get("admin_link") and data.get("admin_link_key"))
    has_bundle = bool(data.get("admin_links"))
    if not has_single and not has_bundle:
        await callback.answer("Сначала создай ссылку.", show_alert=True)
        return
    await state.set_state(AdminMakeLinkState.waiting_user)
    await callback.message.edit_text(
        "📤 Напиши <b>user_id</b> человека.\n"
        "Ему уйдёт ссылка, тариф откроется.\n\n"
        "/cancel — отмена",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ibtn("Назад", "down", callback_data="admin_makelink")]
        ])
    )
    await callback.answer()


@router.message(AdminMakeLinkState.waiting_user)
async def admin_link_send_user(message: Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS:
        return
    if (message.text or "") in ("/cancel", "/start"):
        await state.clear()
        await message.answer(f"{tg_e('settings')} <b>Админ-панель</b>", reply_markup=admin_kb())
        return
    raw = (message.text or "").strip()
    try:
        target_id = int(raw)
    except ValueError:
        await message.answer("❌ Нужен числовой user_id.")
        return

    data = await state.get_data()
    links = data.get("admin_links") or {}
    link = data.get("admin_link")
    key = data.get("admin_link_key")

    if links:
        db.grant_purchase(target_id, BUNDLE_KEY)
        name = "Все каналы"
        link_text = "\n".join(f"{TARIFF_SHORT.get(k, k)}: {v}" for k, v in links.items())
        try:
            await bot.send_message(
                target_id,
                f"🔗 <b>{name}</b>\n\n{link_text}\n\n"
                "Одноразовые: каждая ссылка рассчитана на 1 вход.",
            )
            await message.answer(
                f"✅ Все ссылки отправлены <code>{target_id}</code>",
                reply_markup=admin_kb()
            )
        except Exception as e:
            await message.answer(
                f"❌ Не дошло до юзера: {e}\n\n"
                f"Ссылки всё равно живы и находятся выше.",
                reply_markup=admin_kb()
            )
        await state.clear()
        return

    if not link or not key:
        await state.clear()
        await message.answer("❌ Ссылка потерялась. Создай заново.", reply_markup=admin_kb())
        return

    db.add_tariff(target_id, key)
    name = TARIFF_SHORT.get(key) or key
    try:
        await bot.send_message(
            target_id,
            f"🔗 <b>Ссылка на {name}</b>\n\n"
            f"{link}\n\n"
            f"Одноразовая: зайдёт один человек — и всё.",
        )
        await message.answer(
            f"✅ Отправил <code>{target_id}</code>\n{link}",
            reply_markup=admin_kb()
        )
    except Exception as e:
        await message.answer(
            f"❌ Не дошло до юзера: {e}\n\n"
            f"Ссылка всё равно жива:\n<code>{link}</code>",
            reply_markup=admin_kb()
        )
    await state.clear()

def _price_field_kb(tariff_key: str):
    return InlineKeyboardMarkup(inline_keyboard=[
        [ibtn("Карта ₽", "wallet", callback_data=f"setprice_field:{tariff_key}:price")],
        [ibtn("Крипта $", "cryptobot", callback_data=f"setprice_field:{tariff_key}:price_usd")],
        [ibtn("Stars ⭐", "gift", callback_data=f"setprice_field:{tariff_key}:price_stars")],
        [ibtn("Назад", "down", callback_data="admin_setprice")],
    ])


@router.callback_query(F.data.startswith("setprice_tariff:"))
async def setprice_tariff(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    tariff_key = callback.data.split(":", 1)[1]
    tariff = db.get_tariff(tariff_key)
    if not tariff:
        await callback.answer("❌ Тариф не найден.", show_alert=True)
        return
    await state.clear()
    await callback.message.edit_text(
        f"{tg_e('coin')} <b>{tariff['name']}</b>\n\n"
        f"Карта: <b>{tariff['price']} ₽</b>\n"
        f"Крипта: <b>${tariff.get('price_usd') or 0}</b>\n"
        f"Stars: <b>{tariff.get('price_stars') or 0} ⭐</b>\n\n"
        "Что меняем?",
        reply_markup=_price_field_kb(tariff_key)
    )
    await callback.answer()


@router.callback_query(F.data.startswith("setprice_field:"))
async def setprice_field(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    _, tariff_key, field = callback.data.split(":", 2)
    tariff = db.get_tariff(tariff_key)
    if not tariff or field not in ("price", "price_usd", "price_stars"):
        await callback.answer("❌ Ошибка.", show_alert=True)
        return
    labels = {
        "price": ("Карта ₽", str(tariff["price"])),
        "price_usd": ("Крипта $", str(tariff.get("price_usd") or 0)),
        "price_stars": ("Stars ⭐", str(tariff.get("price_stars") or 0)),
    }
    label, current = labels[field]
    await state.update_data(setprice_key=tariff_key, setprice_field=field)
    await callback.message.edit_text(
        f"{tg_e('pencil')} <b>{tariff['name']}</b> · {label}\n"
        f"Сейчас: <b>{current}</b>\n\n"
        "Напиши новое число.\n/cancel — отмена"
    )
    await state.set_state(AdminSetPriceState.waiting_price)
    await callback.answer()


@router.message(AdminSetPriceState.waiting_price)
async def process_setprice(message: Message, state: FSMContext):
    if message.text == "/cancel":
        await state.clear()
        await message.answer("❌ Изменение цены отменено.", reply_markup=admin_kb())
        return
    data = await state.get_data()
    tariff_key = data.get("setprice_key")
    field = data.get("setprice_field") or "price"
    if not tariff_key:
        await state.clear()
        await message.answer("❌ Ошибка состояния.", reply_markup=admin_kb())
        return
    raw = (message.text or "").strip().replace(",", ".")
    try:
        if field == "price_usd":
            new_val = float(raw)
            if new_val <= 0:
                raise ValueError
        else:
            new_val = int(float(raw))
            if new_val < 1:
                raise ValueError
    except ValueError:
        await message.answer("❌ Введите корректное положительное число.")
        return
    db.update_tariff_field(tariff_key, field, new_val)
    tariff = db.get_tariff(tariff_key)
    await state.clear()
    await message.answer(
        f"{tg_e('check')} Цена обновлена!\n\n"
        f"<b>{tariff['name']}</b>\n"
        f"Карта: <b>{tariff['price']} ₽</b>\n"
        f"Крипта: <b>${tariff.get('price_usd') or 0}</b>\n"
        f"Stars: <b>{tariff.get('price_stars') or 0} ⭐</b>",
        reply_markup=admin_kb()
    )


def _tt_admin_text() -> str:
    girls = db.get_tt_girls()
    videos, photos = db.tt_totals()
    card = card_number_for(TT_KEY)
    ch = channel_id_for(TT_KEY)
    intro = db.get_setting("tt_section_text") or TT_SECTION_DEFAULT
    preview = intro.replace("\n", " ")
    if len(preview) > 90:
        preview = preview[:90] + "…"
    lines = [
        f"{tg_e('heart')} <b>ТТ Девушку</b>",
        "",
        f"Карта: <code>{card}</code>",
        f"Канал: <code>{ch or 'не задан'}</code>",
        f"Контент: <b>{videos}</b> видео · <b>{photos}</b> фото",
        "",
        f"Текст сверху:\n<i>{preview}</i>",
        "",
    ]
    if not girls:
        lines.append("Список пуст — добавь первую.")
    else:
        for g in girls:
            lines.append(
                f"{g.get('mark') or '✦'} <b>{g['name']}</b> · "
                f"{g['videos']} вид. · {g['photos']} фото"
            )
    return "\n".join(lines)


def _tt_admin_kb():
    girls = db.get_tt_girls()
    rows = [
        [ibtn("Текст раздела", "pencil", callback_data="tt_edit_section")],
        [ibtn("Добавить девушку", "add_text", callback_data="tt_add")],
        [ibtn("Карта ТТ", "wallet", callback_data="tt_set_card")],
        [ibtn("ID канала ТТ", "link", callback_data="tt_set_channel")],
        [ibtn("Обычная карта", "wallet", callback_data="tt_set_card_main")],
    ]
    for g in girls:
        rows.append([
            InlineKeyboardButton(text=f"✎ {g['name']}", callback_data=f"tt_edit_text:{g['id']}"),
            InlineKeyboardButton(text="🗑", callback_data=f"tt_del:{g['id']}"),
        ])
    rows.append([ibtn("Назад", "down", callback_data="go_admin")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data == "admin_ttgirls")
async def admin_ttgirls(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    await state.clear()
    await callback.message.edit_text(_tt_admin_text(), reply_markup=_tt_admin_kb())
    await callback.answer()


@router.callback_query(F.data == "admin_pe_help")
async def admin_pe_help(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    await callback.message.edit_text(
        pe_cheatsheet(),
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ibtn("Назад", "down", callback_data="go_admin")]
        ])
    )
    await callback.answer()


@router.callback_query(F.data == "tt_add")
async def tt_add(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    await state.set_state(AdminTtGirlState.waiting_name)
    await callback.message.edit_text(
        f"{tg_e('add_text')} <b>Новая девушка</b>\n\n"
        "Напиши имя.\n/cancel — отмена",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ibtn("Отмена", "cross", callback_data="admin_ttgirls")]
        ])
    )
    await callback.answer()


@router.message(AdminTtGirlState.waiting_name)
async def tt_add_name(message: Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS:
        return
    if (message.text or "") in ("/cancel", "/start"):
        await state.clear()
        await message.answer(_tt_admin_text(), reply_markup=_tt_admin_kb())
        return
    name = (message.text or "").strip()
    if not name:
        await message.answer("❌ Имя не может быть пустым.")
        return
    await state.update_data(tt_name=name)
    await state.set_state(AdminTtGirlState.waiting_videos)
    await message.answer("Сколько видео? Только число.")


@router.message(AdminTtGirlState.waiting_videos)
async def tt_add_videos(message: Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS:
        return
    if (message.text or "") in ("/cancel", "/start"):
        await state.clear()
        await message.answer(_tt_admin_text(), reply_markup=_tt_admin_kb())
        return
    try:
        videos = int((message.text or "").strip())
        if videos < 0:
            raise ValueError
    except ValueError:
        await message.answer("❌ Нужно целое число 0 или больше.")
        return
    await state.update_data(tt_videos=videos)
    await state.set_state(AdminTtGirlState.waiting_photos)
    await message.answer("Сколько фото? Только число.")


@router.message(AdminTtGirlState.waiting_photos)
async def tt_add_photos(message: Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS:
        return
    if (message.text or "") in ("/cancel", "/start"):
        await state.clear()
        await message.answer(_tt_admin_text(), reply_markup=_tt_admin_kb())
        return
    try:
        photos = int((message.text or "").strip())
        if photos < 0:
            raise ValueError
    except ValueError:
        await message.answer("❌ Нужно целое число 0 или больше.")
        return
    data = await state.get_data()
    name = data.get("tt_name") or "Без имени"
    videos = int(data.get("tt_videos") or 0)
    girl_id = db.add_tt_girl(name, videos, photos)
    await state.update_data(tt_edit_girl_id=girl_id)
    await state.set_state(AdminTtGirlState.waiting_description)
    await message.answer(
        f"{tg_e('check')} <b>{name}</b> добавлена.\n\n"
        "Теперь напиши короткое описание под её кнопкой.\n"
        "Можно шорткоды <code>:heart:</code> <code>:fire:</code>\n"
        "Пропуск — отправь <code>-</code>"
    )


@router.message(AdminTtGirlState.waiting_description)
async def tt_add_description(message: Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS:
        return
    data = await state.get_data()
    girl_id = data.get("tt_edit_girl_id")
    raw = (message.text or message.caption or "").strip()
    if raw not in ("-", "/cancel", "/start") and girl_id:
        db.update_tt_girl_description(girl_id, raw)
    await state.clear()
    await message.answer(_tt_admin_text(), reply_markup=_tt_admin_kb())


@router.callback_query(F.data == "tt_edit_section")
async def tt_edit_section(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    current = db.get_setting("tt_section_text") or TT_SECTION_DEFAULT
    await state.set_state(AdminTtGirlState.waiting_section_text)
    await callback.message.edit_text(
        f"{tg_e('pencil')} <b>Текст раздела ТТ Девушки</b>\n\n"
        f"Сейчас:\n{apply_pe(current)}\n\n"
        "Пришли новый текст. Шорткоды: <code>:heart:</code> <code>:fire:</code>\n"
        "/cancel — отмена",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ibtn("Отмена", "cross", callback_data="admin_ttgirls")]
        ])
    )
    await callback.answer()


@router.message(AdminTtGirlState.waiting_section_text)
async def tt_save_section_text(message: Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS:
        return
    raw = (message.text or message.caption or "").strip()
    if raw in ("/cancel", "/start") or not raw:
        await state.clear()
        await message.answer(_tt_admin_text(), reply_markup=_tt_admin_kb())
        return
    db.set_setting("tt_section_text", raw)
    await state.clear()
    await message.answer(f"{tg_e('check')} Текст раздела обновлён.", reply_markup=_tt_admin_kb())


@router.callback_query(F.data.startswith("tt_edit_text:"))
async def tt_edit_text(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    girl_id = int(callback.data.split(":", 1)[1])
    girl = db.get_tt_girl(girl_id)
    if not girl:
        await callback.answer("Не найдена.", show_alert=True)
        return
    await state.update_data(tt_edit_girl_id=girl_id)
    await state.set_state(AdminTtGirlState.waiting_girl_text)
    current = (girl.get("description") or "").strip() or "—"
    await callback.message.edit_text(
        f"{tg_e('pencil')} Описание <b>{girl['name']}</b>\n\n"
        f"Сейчас:\n{apply_pe(current)}\n\n"
        "Пришли новый текст. Шорткоды можно.\n"
        "<code>-</code> — очистить · /cancel — отмена",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ibtn("Отмена", "cross", callback_data="admin_ttgirls")]
        ])
    )
    await callback.answer()


@router.message(AdminTtGirlState.waiting_girl_text)
async def tt_save_girl_text(message: Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS:
        return
    data = await state.get_data()
    girl_id = data.get("tt_edit_girl_id")
    raw = (message.text or message.caption or "").strip()
    if raw in ("/cancel", "/start") or not girl_id:
        await state.clear()
        await message.answer(_tt_admin_text(), reply_markup=_tt_admin_kb())
        return
    db.update_tt_girl_description(girl_id, "" if raw == "-" else raw)
    await state.clear()
    await message.answer(f"{tg_e('check')} Текст обновлён.", reply_markup=_tt_admin_kb())


@router.callback_query(F.data.startswith("tt_del:"))
async def tt_del(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    girl_id = int(callback.data.split(":", 1)[1])
    girl = db.get_tt_girl(girl_id)
    db.delete_tt_girl(girl_id)
    await callback.answer(f"Удалил {girl['name']}" if girl else "Удалил")
    await callback.message.edit_text(_tt_admin_text(), reply_markup=_tt_admin_kb())


@router.callback_query(F.data == "tt_set_card")
async def tt_set_card(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    await state.set_state(AdminSettingsState.waiting_card_tt)
    await callback.message.edit_text(
        f"{tg_e('wallet')} Карта для <b>ТТ Девушку</b>\n"
        f"Сейчас: <code>{card_number_for(TT_KEY)}</code>\n\n"
        "Пришли новый номер карты.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ibtn("Отмена", "cross", callback_data="admin_ttgirls")]
        ])
    )
    await callback.answer()


@router.callback_query(F.data == "tt_set_card_main")
async def tt_set_card_main(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    await state.set_state(AdminSettingsState.waiting_card)
    await callback.message.edit_text(
        f"{tg_e('wallet')} Карта для остальных тарифов\n"
        f"Сейчас: <code>{card_number_for('caucasus')}</code>\n\n"
        "Пришли новый номер карты.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ibtn("Отмена", "cross", callback_data="admin_ttgirls")]
        ])
    )
    await callback.answer()


@router.callback_query(F.data == "tt_set_channel")
async def tt_set_channel(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    await state.set_state(AdminSettingsState.waiting_channel_tt)
    await callback.message.edit_text(
        f"{tg_e('link')} ID приват-канала <b>ТТ Девушку</b>\n"
        f"Сейчас: <code>{channel_id_for(TT_KEY) or 'не задан'}</code>\n\n"
        "Пришли ID вида <code>-1001234567890</code>.\n"
        "Бот должен быть админом канала с правом создавать ссылки.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ibtn("Отмена", "cross", callback_data="admin_ttgirls")]
        ])
    )
    await callback.answer()


@router.message(AdminSettingsState.waiting_card_tt)
async def tt_save_card_tt(message: Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS:
        return
    raw = (message.text or "").strip().replace(" ", "")
    if raw in ("/cancel", "/start") or not raw:
        await state.clear()
        await message.answer(_tt_admin_text(), reply_markup=_tt_admin_kb())
        return
    db.set_setting("card_number_tt", raw)
    await state.clear()
    await message.answer(f"{tg_e('check')} Карта ТТ сохранена: <code>{raw}</code>", reply_markup=_tt_admin_kb())


@router.message(AdminSettingsState.waiting_card)
async def tt_save_card_main(message: Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS:
        return
    raw = (message.text or "").strip().replace(" ", "")
    if raw in ("/cancel", "/start") or not raw:
        await state.clear()
        await message.answer(_tt_admin_text(), reply_markup=_tt_admin_kb())
        return
    db.set_setting("card_number", raw)
    await state.clear()
    await message.answer(f"{tg_e('check')} Основная карта сохранена: <code>{raw}</code>", reply_markup=_tt_admin_kb())


@router.message(AdminSettingsState.waiting_channel_tt)
async def tt_save_channel(message: Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS:
        return
    raw = (message.text or "").strip()
    if raw in ("/cancel", "/start"):
        await state.clear()
        await message.answer(_tt_admin_text(), reply_markup=_tt_admin_kb())
        return
    try:
        cid = int(raw)
    except ValueError:
        await message.answer("❌ Нужен числовой ID канала, например <code>-1001234567890</code>")
        return
    db.set_setting("tt_channel_id", str(cid))
    await state.clear()
    await message.answer(f"{tg_e('check')} Канал ТТ: <code>{cid}</code>", reply_markup=_tt_admin_kb())

@router.callback_query(F.data == "admin_promo")
async def admin_promo(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    await callback.message.edit_text(f"{tg_e('tag')} <b>Управление промокодами</b>", reply_markup=admin_promo_kb())
    await callback.answer()

@router.callback_query(F.data == "admin_promo_create")
async def admin_promo_create(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    await callback.message.edit_text(
        f"{tg_e('add_text')} <b>Создание промокода</b>\n\n"
        "Введите код промокода (латиница, цифры, без пробелов):\n"
        "Для отмены: /cancel"
    )
    await state.set_state(AdminPromoState.waiting_code)
    await callback.answer()

@router.message(AdminPromoState.waiting_code)
async def admin_promo_code(message: Message, state: FSMContext):
    if message.text == "/cancel":
        await state.clear()
        await message.answer("❌ Отменено.", reply_markup=admin_kb())
        return
    code = message.text.strip().upper()
    if not code:
        await message.answer("❌ Код не может быть пустым.")
        return
    if db.get_promo(code):
        await message.answer("❌ Промокод с таким кодом уже существует. Введите другой.")
        return
    await state.update_data(promo_code=code)
    await message.answer("Введите процент скидки (число от 1 до 100):")
    await state.set_state(AdminPromoState.waiting_discount)

@router.message(AdminPromoState.waiting_discount)
async def admin_promo_discount(message: Message, state: FSMContext):
    if message.text == "/cancel":
        await state.clear()
        await message.answer("❌ Отменено.", reply_markup=admin_kb())
        return
    try:
        discount = int(message.text.strip())
        if not 1 <= discount <= 100:
            raise ValueError
    except ValueError:
        await message.answer("❌ Введите число от 1 до 100.")
        return
    await state.update_data(promo_discount=discount)
    await message.answer("Введите максимальное количество активаций:")
    await state.set_state(AdminPromoState.waiting_max_uses)

@router.message(AdminPromoState.waiting_max_uses)
async def admin_promo_max_uses(message: Message, state: FSMContext):
    if message.text == "/cancel":
        await state.clear()
        await message.answer("❌ Отменено.", reply_markup=admin_kb())
        return
    try:
        max_uses = int(message.text.strip())
        if max_uses < 1:
            raise ValueError
    except ValueError:
        await message.answer("❌ Введите целое положительное число.")
        return
    data = await state.get_data()
    code = data.get("promo_code")
    discount = data.get("promo_discount")
    db.create_promo(code, discount, max_uses)
    await state.clear()
    await message.answer(
        f"✅ Промокод <b>{code}</b> создан!\n"
        f"Скидка: {discount}%\n"
        f"Макс. использований: {max_uses}",
        reply_markup=admin_kb()
    )

@router.callback_query(F.data == "admin_promo_list")
async def admin_promo_list(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    promos = db.list_promos()
    if not promos:
        text = f"{tg_e('file')} <b>Список промокодов пуст.</b>"
    else:
        text = f"{tg_e('file')} <b>Список промокодов:</b>\n\n"
        for p in promos:
            text += (
                f"<b>{p['code']}</b> — скидка {p['discount_percent']}%, "
                f"использовано {p['used']}/{p['max_uses']}, "
                f"{'✅ активен' if p['is_active'] else '❌ неактивен'}\n"
            )
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [ibtn("Назад", "down", callback_data="admin_promo")]
    ])
    await callback.message.edit_text(text, reply_markup=kb)
    await callback.answer()

@router.callback_query(F.data == "admin_promo_delete")
async def admin_promo_delete(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    await callback.message.edit_text(
        f"{tg_e('trash')} <b>Удаление промокода</b>\n\n"
        "Введите код промокода, который нужно удалить:\n"
        "Для отмены: /cancel"
    )
    await state.set_state(AdminPromoState.waiting_delete)
    await callback.answer()

@router.message(AdminPromoState.waiting_delete)
async def admin_promo_delete_process(message: Message, state: FSMContext):
    if message.text == "/cancel":
        await state.clear()
        await message.answer("❌ Отменено.", reply_markup=admin_kb())
        return
    code = message.text.strip().upper()
    promo = db.get_promo(code)
    if not promo:
        await message.answer("❌ Промокод не найден. Попробуйте снова.")
        return
    db.delete_promo(code)
    await state.clear()
    await message.answer(f"✅ Промокод <b>{code}</b> удалён.", reply_markup=admin_kb())

@router.callback_query(F.data == "noop")
async def noop(callback: CallbackQuery):
    await callback.answer()

# ==================== TELETHON: УВЕДОМЛЕНИЯ О ПОКУПКАХ STARS ====================
def parse_star_purchase(text: str) -> Optional[dict]:
    """Распознаём только полный успешный чек ожидаемого магазина."""
    if not text or len(text) > 16000:
        return None

    fields = {}
    labels = {"статус", "бот", "транзакция", "id покупки", "отправитель", "получатель", "товар"}
    for line in text.splitlines():
        # Перед названием поля в чеке может стоять emoji.
        match = re.fullmatch(r"[^\w]*([A-Za-zА-Яа-яЁё ]+):\s*(.*?)\s*", line.strip())
        if not match:
            continue
        name, value = match.group(1).strip().casefold(), match.group(2)
        if name not in labels:
            continue
        if name in fields:
            return None
        fields[name] = value

    if fields.keys() != labels or fields["статус"].casefold() != "успешно":
        return None
    if fields["бот"].casefold() != "@" + STARS_PROVIDER_BOT:
        return None
    sender = re.fullmatch(r"([1-9]\d{0,14})(?:\s+@[A-Za-z0-9_]{5,32})?", fields["отправитель"])
    recipient = re.fullmatch(r"@([A-Za-z0-9_]{5,32})", fields["получатель"])
    product = re.fullmatch(r"([1-9]\d{0,8})\s+зв[её]зд(?:а|ы)?", fields["товар"], re.IGNORECASE)
    purchase_id = fields["id покупки"].lower()
    transaction_id = fields["транзакция"].upper()
    if not sender or not recipient or not product:
        return None
    if not all(re.fullmatch(r"[A-Za-z0-9_-]{8,128}", value) for value in (purchase_id, transaction_id)):
        return None
    return {
        "user_id": int(sender.group(1)),
        "recipient": recipient.group(1).lower(),
        "stars": int(product.group(1)),
        "purchase_id": purchase_id,
        "transaction_id": transaction_id,
    }


async def _star_notice_peer(client):
    """Получаем настоящий Telegram ID бота, не доверяем имени в самом тексте."""
    key = id(client)
    if key not in _star_notice_peers:
        peer = await client.get_entity("@" + STARS_NOTICE_BOT)
        if not getattr(peer, "bot", False):
            raise ValueError("STARS_NOTICE_BOT должен указывать на Telegram-бота")
        _star_notice_peers[key] = peer
    return _star_notice_peers[key]


async def process_star_notice(client, message, source: str = ""):
    if not message or not getattr(message, "date", None):
        return
    if getattr(message, "out", False) or getattr(message, "fwd_from", None):
        return
    peer = await _star_notice_peer(client)
    if getattr(message, "sender_id", None) != peer.id or getattr(message, "chat_id", None) != peer.id:
        return
    receipt = parse_star_purchase(getattr(message, "raw_text", "") or "")
    if not receipt:
        return

    payment = db.claim_star_purchase(receipt, int(message.date.timestamp()))
    if not payment:
        return

    user_id, tariff_key = payment["user_id"], payment["tariff_key"]
    stars = receipt["stars"]
    try:
        await _award_referral_commission(
            user_id, f"stars:{payment['id']}", float(payment.get("amount_rub") or 0), tariff_key
        )
    except Exception:
        logger.exception("Не удалось начислить реферальную комиссию Stars по заявке %s", payment["id"])

    await notify_purchase_access(
        user_id, tariff_key,
        f"{tg_e('check')} <b>Оплата подтверждена!</b>\n\n"
        f"Зачислено <b>{stars} ⭐</b> на аккаунт <b>@{html.escape(receipt['recipient'])}</b>.",
    )

    tariff = db.get_tariff(tariff_key)
    tariff_name = html.escape(str(tariff["name"] if tariff else tariff_key))
    for admin_id in ADMIN_IDS:
        try:
            await bot.send_message(
                admin_id,
                f"{tg_e('gift')} <b>Оплата Stars подтверждена!</b>\n\n"
                f"Пользователь: <code>{user_id}</code>\n"
                f"Тариф: {tariff_name}\n"
                f"Звёзд: <b>{stars}</b> ⭐\n"
                f"Получатель: @{html.escape(receipt['recipient'])}\n"
                f"ID покупки: <code>{html.escape(receipt['purchase_id'])}</code>"
            )
        except Exception as e:
            logger.error("Не удалось уведомить админа %s: %s", admin_id, e)
    logger.info("[%s] Подтверждена заявка Stars #%s", source, payment["id"])


# ==================== ФОНОВАЯ ПРОВЕРКА CRYPTO ====================
async def crypto_checker():
    while True:
        try:
            pending = db.get_pending_crypto_payments()
            for p in pending:
                invoice_id = p.get("invoice_id")
                if not invoice_id:
                    continue
                pay_token = owner_crypto_token()
                if p.get("partner_id"):
                    partner = db.get_partner(int(p["partner_id"]))
                    if partner and (partner.get("crypto_token") or "").strip():
                        pay_token = partner["crypto_token"].strip()
                status = await check_crypto_invoice(invoice_id, token=pay_token)
                if status == "paid":
                    logger.info(f"Crypto invoice {invoice_id} paid")
                    db.mark_payment_approved_by_invoice(invoice_id)
                    user_id = p["user_id"]
                    tariff_key = p["tariff_key"]
                    db.grant_purchase(user_id, tariff_key)
                    await _award_referral_commission(
                        user_id, f"manual:{p['id']}",
                        float(p.get("discounted_price") or 0), tariff_key
                    )
                    await notify_purchase_access(
                        user_id,
                        tariff_key,
                        f"{tg_e('check')} <b>Оплата найдена!</b>\n\nКрипто-платёж получен.",
                    )
                    for admin_id in ADMIN_IDS:
                        try:
                            await bot.send_message(
                                admin_id,
                                f"{tg_e('coin')} <b>Автооплата Crypto!</b>\n\n"
                                f"Пользователь: <code>{user_id}</code>\n"
                                f"Тариф: {tariff_key}\n"
                                f"Invoice: {invoice_id}"
                            )
                        except Exception:
                            pass
        except Exception as e:
            logger.error(f"crypto_checker error: {e}")
        await asyncio.sleep(20)


# ==================== ФОНОВАЯ ПРОВЕРКА PLATEGA ====================
async def platega_checker():
    while True:
        try:
            now = int(time.time())
            for inv in db.get_platega_to_check(now):
                try:
                    status = await platega_get_status(inv["transaction_id"])
                    if status == "CONFIRMED":
                        logger.info(f"Platega {inv['transaction_id']} paid (was {inv['status']})")
                        await _platega_complete(inv)
                        continue
                    if inv["status"] != "PENDING":
                        continue
                    if status in ("CANCELED", "CANCELLED", "CHARGEBACKED"):
                        db.set_platega_status(inv["id"], "CANCELLED")
                        db.set_manual_payment_status(inv.get("payment_id"), "CANCELLED")
                        new_status = "CANCELLED"
                    elif now >= int(inv["expires_at"]):
                        db.set_platega_status(inv["id"], "EXPIRED")
                        db.set_manual_payment_status(inv.get("payment_id"), "EXPIRED")
                        new_status = "EXPIRED"
                    else:
                        continue
                    if inv.get("chat_id") and inv.get("message_id"):
                        kb = InlineKeyboardMarkup(inline_keyboard=[
                            [ibtn("Назад", "down", callback_data="buy_tariff_back")],
                        ])
                        txt = (
                            f"{tg_e('cross')} <b>Время на оплату истекло</b>\n\nСчёт закрыт. Создайте новый, если ещё нужен доступ."
                            if new_status == "EXPIRED" else
                            f"{tg_e('cross')} <b>Счёт отменён</b>"
                        )
                        try:
                            await bot.edit_message_text(txt, chat_id=inv["chat_id"],
                                                        message_id=inv["message_id"], reply_markup=kb)
                        except Exception:
                            pass
                except Exception as e:
                    logger.error(f"platega_checker invoice error: {e}")
        except Exception as e:
            logger.error(f"platega_checker error: {e}")
        await asyncio.sleep(10)


# ==================== РЕЗЕРВНАЯ ПРОВЕРКА УВЕДОМЛЕНИЙ ====================
_star_notice_peers = {}


async def _scan_one_star_client(client, last_ids: dict):
    peer = await _star_notice_peer(client)
    key = id(client)
    last_id = last_ids.get(key)
    if last_id is None:
        # После перезапуска проверяем недавние сообщения; БД исключает повторную оплату.
        cutoff = time.time() - 86400
        recent = []
        async for message in client.iter_messages(peer):
            if message.date.timestamp() < cutoff:
                break
            recent.append(message)
        for message in reversed(recent):
            await process_star_notice(client, message, "scanner")
            last_ids[key] = message.id
        if not recent:
            last_ids[key] = 0
    else:
        async for message in client.iter_messages(peer, min_id=last_id, reverse=True):
            await process_star_notice(client, message, "scanner")
            last_ids[key] = message.id


async def star_purchase_scanner():
    last_ids = {}
    while True:
        for client in list(star_clients):
            try:
                await _scan_one_star_client(client, last_ids)
            except Exception:
                logger.exception("Ошибка резервной проверки Stars")
        await asyncio.sleep(30)


def _bind_star_handlers(client, label: str):
    @client.on(events.NewMessage(incoming=True))
    async def _on_new(event):
        try:
            # Сначала отбрасываем личные чаты, которые не принадлежат боту уведомлений.
            if not event.is_private:
                return
            await process_star_notice(client, event.message, label)
        except Exception:
            logger.exception("Ошибка обработки уведомления Stars (%s)", label)


async def start_star_session(session_string: str, label: str):
    session_string = (session_string or "").strip()
    if not session_string or session_string in _star_client_keys:
        return None
    client = TelegramClient(StringSession(session_string), API_ID, API_HASH)
    _bind_star_handlers(client, label)
    await client.start()
    me = await client.get_me()
    star_clients.append(client)
    _star_client_keys.add(session_string)
    logger.info(f"Stars-аккаунт {label}: {me.first_name} (@{me.username}) id={me.id}")
    return me


async def start_configured_star_accounts():
    extra = (db.get_setting("stars_session_2") or "").strip()
    if extra:
        try:
            await start_star_session(extra, "account2")
        except Exception as e:
            logger.error(f"Не удалось запустить Stars-аккаунт 2: {e}")
    for partner in db.list_partners():
        sess = (partner.get("stars_session") or "").strip()
        if not sess:
            continue
        try:
            await start_star_session(sess, f"partner:{partner.get('code')}")
        except Exception as e:
            logger.error(f"Не удалось запустить Stars партнёра {partner.get('code')}: {e}")


async def _revoke_invite(chat_id: int, invite_link: str, used_by: int = 0):
    try:
        await bot.revoke_chat_invite_link(chat_id=chat_id, invite_link=invite_link)
        logger.info(f"Revoked invite {invite_link} chat={chat_id} used_by={used_by}")
    except Exception as e:
        logger.error(f"revoke failed {invite_link}: {e}")
    db.mark_invite_used(invite_link, used_by)


@router.chat_join_request()
async def on_chat_join_request(event: ChatJoinRequest):
    """Анти-абуз: проверяем, кому принадлежит ссылка, потом одобряем и сразу отзываем её."""
    try:
        invite = event.invite_link
        invite_url = invite.invite_link if invite else None
        if not invite_url:
            await event.decline()
            return

        row = db.get_invite_by_link(invite_url)
        if not row:
            # Чужие/старые ссылки не трогаем автоматически.
            await event.decline()
            return

        user_id = event.from_user.id
        intended = row.get("intended_user_id")
        if intended and int(intended) != int(user_id):
            await event.decline()
            for admin_id in ADMIN_IDS:
                try:
                    await bot.send_message(
                        admin_id,
                        f"🛡 Попытка использовать чужую ссылку\n"
                        f"Ссылка: <code>{invite_url}</code>\n"
                        f"Ожидался: <code>{intended}</code>\n"
                        f"Запросил: <code>{user_id}</code>"
                    )
                except Exception:
                    pass
            return

        if row.get("used") or row.get("revoked"):
            await event.decline()
            return

        # Атомарно занимает ссылку, чтобы параллельные запросы не прошли одновременно.
        if not db.claim_invite(invite_url, user_id):
            await event.decline()
            return

        try:
            await event.approve()
        except Exception:
            # Ссылка уже занята; стараемся погасить её даже при ошибке approve.
            db.revoke_invite_record(invite_url)
            await _revoke_invite(event.chat.id, invite_url, user_id)
            raise

        await _revoke_invite(event.chat.id, invite_url, user_id)

        name = TARIFF_SHORT.get(row.get("tariff_key") or "", "канал")
        for admin_id in ADMIN_IDS:
            try:
                await bot.send_message(
                    admin_id,
                    f"🔒 Ссылка погашена\n"
                    f"Канал: {name}\n"
                    f"Зашёл: <code>{user_id}</code>\n"
                    f"<code>{invite_url}</code>"
                )
            except Exception:
                pass
    except Exception as e:
        logger.error(f"on_chat_join_request error: {e}", exc_info=True)


@router.chat_member()
async def on_chat_member(event: ChatMemberUpdated):
    """Fallback для старых/админских ссылок без join request: вход -> отзыв ссылки."""
    try:
        old = event.old_chat_member.status if event.old_chat_member else ""
        new = event.new_chat_member.status if event.new_chat_member else ""
        joined = old in ("left", "kicked", "restricted") or old == ""
        now_in = new in ("member", "administrator", "restricted", "creator")
        if not (joined and now_in):
            return

        invite = event.invite_link
        if not invite or not invite.invite_link:
            return

        used_by = event.new_chat_member.user.id if event.new_chat_member and event.new_chat_member.user else 0
        await _revoke_invite(event.chat.id, invite.invite_link, used_by)

        row = db.get_invite_by_link(invite.invite_link)
        name = TARIFF_SHORT.get((row or {}).get("tariff_key") or "", "канал")
        for admin_id in ADMIN_IDS:
            try:
                await bot.send_message(
                    admin_id,
                    f"🔒 Ссылка погашена\n"
                    f"Канал: {name}\n"
                    f"Зашёл: <code>{used_by}</code>\n"
                    f"<code>{invite.invite_link}</code>"
                )
            except Exception:
                pass
    except Exception as e:
        logger.error(f"on_chat_member error: {e}", exc_info=True)


# ==================== РЕКВИЗИТЫ И ПАРТНЁРЫ ====================
def _mask(value: str, keep: int = 4) -> str:
    value = (value or "").strip()
    if not value:
        return "не задан"
    if len(value) <= keep:
        return "•" * len(value)
    return value[:keep] + "…" + value[-2:]


async def _bot_link(code: str) -> str:
    username = db.get_setting("bot_username") or "GpsMarket_Bot"
    try:
        me = await bot.get_me()
        if me.username:
            username = me.username
            db.set_setting("bot_username", username)
    except Exception:
        pass
    return f"https://t.me/{username}?start=p_{code}"


def _requisites_text() -> str:
    card = card_number_for("caucasus")
    card_tt = card_number_for(TT_KEY)
    stars_2 = db.get_setting("stars_username_2") or "не задан"
    sess2 = "подключён" if (db.get_setting("stars_session_2") or "").strip() else "нет"
    lines = [
        f"{tg_e('wallet')} <b>Реквизиты</b>",
        "",
        f"Карта: <code>{card}</code>",
        f"Карта ТТ: <code>{card_tt}</code>",
        f"CryptoBot: <code>{_mask(owner_crypto_token(), 6)}</code>",
        f"Stars аккаунт 1: @{owner_stars_username()}",
        f"Stars аккаунт 2: @{stars_2} · сессия {sess2}",
        f"Ссылка на звёзды: {owner_stars_bot_url()}",
        "",
        "Партнёрская ссылка вида <code>?start=p_КОД</code>.",
        "Кто зашёл по ней — платит на реквизиты партнёра.",
        "",
        "<b>Партнёры:</b>",
    ]
    partners = db.list_partners()
    if not partners:
        lines.append("пока нет")
    for ptn in partners:
        lines.append(
            f"• <b>{ptn['code']}</b> · {ptn['name']} · "
            f"юзеров {db.count_partner_users(ptn['id'])}"
        )
    return "\n".join(lines)


def _requisites_kb():
    rows = [
        [ibtn("Моя карта", "wallet", callback_data="req_my:card")],
        [ibtn("Моя карта ТТ", "wallet", callback_data="req_my:card_tt")],
        [ibtn("Мой CryptoBot токен", "cryptobot", callback_data="req_my:crypto")],
        [ibtn("Stars аккаунт 1", "gift", callback_data="req_my:stars_user")],
        [ibtn("Stars аккаунт 2", "gift", callback_data="req_stars2")],
        [ibtn("Ссылка на дешёвые звёзды", "link", callback_data="req_my:stars_url")],
        [ibtn("Новый партнёр", "add_text", callback_data="req_new")],
    ]
    for ptn in db.list_partners():
        rows.append([InlineKeyboardButton(
            text=f"{ptn['code']} · {ptn['name']}",
            callback_data=f"req_partner:{ptn['id']}"
        )])
    rows.append([ibtn("Назад", "down", callback_data="go_admin")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _partner_text(ptn: dict, link: str = "") -> str:
    return (
        f"{tg_e('profile')} <b>{ptn['name']}</b> · <code>{ptn['code']}</code>\n\n"
        f"Telegram ID кабинета: <code>{ptn.get('user_id') or 'не задан'}</code>\n"
        f"Зашло по ссылке: <b>{db.count_partner_users(ptn['id'])}</b>\n\n"
        f"Карта: <code>{ptn.get('card_number') or '—'}</code>\n"
        f"Карта ТТ: <code>{ptn.get('card_number_tt') or '—'}</code>\n"
        f"CryptoBot: <code>{_mask(ptn.get('crypto_token') or '')}</code>\n"
        f"Stars: @{ptn.get('stars_username') or '—'}\n"
        f"Сессия Stars: {'задана' if (ptn.get('stars_session') or '').strip() else 'нет'}\n"
        f"Ссылка на звёзды: {ptn.get('stars_bot_url') or 'общая'}\n\n"
        + (f"Ссылка:\n<code>{link}</code>" if link else "Ссылка появится после кода.")
    )


def _partner_kb(partner_id: int):
    return InlineKeyboardMarkup(inline_keyboard=[
        [ibtn("Ссылка", "link", callback_data=f"req_link:{partner_id}")],
        [ibtn("Карта", "wallet", callback_data=f"req_pf:card_number:{partner_id}")],
        [ibtn("Карта ТТ", "wallet", callback_data=f"req_pf:card_number_tt:{partner_id}")],
        [ibtn("Токен CryptoBot", "cryptobot", callback_data=f"req_pf:crypto_token:{partner_id}")],
        [ibtn("Аккаунт Stars", "gift", callback_data=f"req_pf:stars_username:{partner_id}")],
        [ibtn("Сессия Stars", "bot", callback_data=f"req_pf:stars_session:{partner_id}")],
        [ibtn("Ссылка на звёзды", "link", callback_data=f"req_pf:stars_bot_url:{partner_id}")],
        [ibtn("Telegram ID кабинета", "profile", callback_data=f"req_pf:user_id:{partner_id}")],
        [ibtn("Удалить партнёра", "trash", callback_data=f"req_del:{partner_id}")],
        [ibtn("Назад", "down", callback_data="admin_requisites")],
    ])


@router.callback_query(F.data == "admin_requisites")
async def admin_requisites(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    await state.clear()
    await callback.message.edit_text(_requisites_text(), reply_markup=_requisites_kb())
    await callback.answer()


@router.callback_query(F.data == "req_stars2")
async def req_stars2(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    username = db.get_setting("stars_username_2") or "не задан"
    sess = "задана" if (db.get_setting("stars_session_2") or "").strip() else "нет"
    await callback.message.edit_text(
        f"{tg_e('gift')} <b>Второй аккаунт для Stars</b>\n\n"
        f"Куда дарить: @{username}\n"
        f"Сессия: {sess}\n\n"
        "Этот аккаунт слушает подарки вместе с основным. "
        "Сессия должна быть снята с тем же API_ID, что и основной аккаунт.\n"
        "После сохранения бот подключит его сразу, перезапуск не нужен.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ibtn("Username", "profile", callback_data="req_my:stars_user_2")],
            [ibtn("Вставить session", "bot", callback_data="req_my:stars_session_2")],
            [ibtn("Отключить", "trash", callback_data="req_stars2_off")],
            [ibtn("Назад", "down", callback_data="admin_requisites")],
        ])
    )
    await callback.answer()


@router.callback_query(F.data == "req_stars2_off")
async def req_stars2_off(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    db.set_setting("stars_session_2", "")
    await callback.answer("Сессия очищена. Уже запущенный клиент отключится после рестарта.", show_alert=True)
    await callback.message.edit_text(_requisites_text(), reply_markup=_requisites_kb())


@router.callback_query(F.data.startswith("req_my:"))
async def req_my_field(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    field = callback.data.split(":", 1)[1]
    labels = {
        "card": "номер основной карты",
        "card_tt": "номер карты ТТ",
        "crypto": "токен CryptoBot",
        "stars_user": "username Stars-аккаунта 1, без @",
        "stars_user_2": "username Stars-аккаунта 2, без @",
        "stars_url": "ссылку на бота дешёвых звёзд",
        "stars_session_2": "StringSession второго аккаунта",
    }
    await state.update_data(req_target="my", req_field=field)
    await state.set_state(AdminPartnerState.waiting_value)
    await callback.message.edit_text(
        f"Пришли {labels.get(field, field)}.\n/cancel — отмена",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ibtn("Отмена", "cross", callback_data="admin_requisites")]
        ])
    )
    await callback.answer()


@router.callback_query(F.data == "req_new")
async def req_new(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    await state.set_state(AdminPartnerState.waiting_name)
    await callback.message.edit_text(
        "Имя партнёра, как тебе удобно. Например: Ахмад\n/cancel — отмена",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ibtn("Отмена", "cross", callback_data="admin_requisites")]
        ])
    )
    await callback.answer()


@router.message(AdminPartnerState.waiting_name)
async def req_new_name(message: Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS:
        return
    if (message.text or "") in ("/cancel", "/start"):
        await state.clear()
        await message.answer(_requisites_text(), reply_markup=_requisites_kb())
        return
    name = (message.text or "").strip()
    if not name:
        await message.answer("Имя не может быть пустым.")
        return
    await state.update_data(partner_name=name)
    await state.set_state(AdminPartnerState.waiting_code)
    await message.answer("Код ссылки латиницей, например <code>SLWCS</code> или <code>AHMAD</code>")


@router.message(AdminPartnerState.waiting_code)
async def req_new_code(message: Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS:
        return
    if (message.text or "") in ("/cancel", "/start"):
        await state.clear()
        await message.answer(_requisites_text(), reply_markup=_requisites_kb())
        return
    code = re.sub(r"[^A-Za-z0-9_]", "", (message.text or "").strip()).upper()
    if len(code) < 3:
        await message.answer("Код: 3+ символа, латиница и цифры.")
        return
    if db.get_partner_by_code(code):
        await message.answer("Такой код уже есть.")
        return
    data = await state.get_data()
    partner_id = db.create_partner(data.get("partner_name") or code, code)
    await state.clear()
    link = await _bot_link(code)
    ptn = db.get_partner(partner_id)
    await message.answer(_partner_text(ptn, link), reply_markup=_partner_kb(partner_id))


@router.callback_query(F.data.startswith("req_partner:"))
async def req_partner_open(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    await state.clear()
    partner_id = int(callback.data.split(":", 1)[1])
    ptn = db.get_partner(partner_id)
    if not ptn:
        await callback.answer("Не найден.", show_alert=True)
        return
    link = await _bot_link(ptn["code"])
    await callback.message.edit_text(_partner_text(ptn, link), reply_markup=_partner_kb(partner_id))
    await callback.answer()


@router.callback_query(F.data.startswith("req_link:"))
async def req_link(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    ptn = db.get_partner(int(callback.data.split(":", 1)[1]))
    if not ptn:
        await callback.answer("Не найден.", show_alert=True)
        return
    link = await _bot_link(ptn["code"])
    await callback.message.answer(f"Ссылка {ptn['code']}:\n<code>{link}</code>")
    await callback.answer("Ссылка отправлена")


@router.callback_query(F.data.startswith("req_pf:"))
async def req_partner_field(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    _, field, partner_id = callback.data.split(":", 2)
    labels = {
        "card_number": "номер карты",
        "card_number_tt": "номер карты ТТ",
        "crypto_token": "токен CryptoBot",
        "stars_username": "username аккаунта Stars, без @",
        "stars_session": "StringSession аккаунта Stars",
        "stars_bot_url": "ссылку на бота дешёвых звёзд",
        "user_id": "Telegram ID партнёра (число)",
    }
    await state.update_data(req_target="partner", req_field=field, req_partner_id=int(partner_id))
    await state.set_state(AdminPartnerState.waiting_value)
    await callback.message.edit_text(
        f"Пришли {labels.get(field, field)}.\n<code>-</code> очистит поле. /cancel — отмена",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ibtn("Отмена", "cross", callback_data=f"req_partner:{partner_id}")]
        ])
    )
    await callback.answer()


@router.message(AdminPartnerState.waiting_value)
async def req_save_value(message: Message, state: FSMContext):
    if message.from_user.id not in ADMIN_IDS:
        return
    raw = (message.text or "").strip()
    if raw in ("/cancel", "/start"):
        await state.clear()
        await message.answer(_requisites_text(), reply_markup=_requisites_kb())
        return
    data = await state.get_data()
    field = data.get("req_field")
    value = "" if raw == "-" else raw
    if data.get("req_target") == "my":
        mapping = {
            "card": "card_number",
            "card_tt": "card_number_tt",
            "crypto": "crypto_bot_token",
            "stars_user": "stars_username",
            "stars_user_2": "stars_username_2",
            "stars_url": "stars_bot_url",
            "stars_session_2": "stars_session_2",
        }
        key = mapping.get(field)
        if not key:
            await state.clear()
            await message.answer("Неизвестное поле.", reply_markup=_requisites_kb())
            return
        if field in ("stars_user", "stars_user_2"):
            value = value.lstrip("@")
        if field == "card" or field == "card_tt":
            value = value.replace(" ", "")
        db.set_setting(key, value)
        if field == "stars_session_2" and value:
            try:
                me = await start_star_session(value, "account2")
                extra = f" Подключен @{me.username}." if me and me.username else " Подключен."
            except Exception as e:
                extra = f" Не подключился: {e}"
            try:
                await message.delete()
            except Exception:
                pass
            await state.clear()
            await message.answer(f"{tg_e('check')} Аккаунт 2 сохранён.{extra}", reply_markup=_requisites_kb())
            return
        await state.clear()
        await message.answer(f"{tg_e('check')} Сохранено.", reply_markup=_requisites_kb())
        return

    partner_id = data.get("req_partner_id")
    ptn = db.get_partner(partner_id) if partner_id else None
    if not ptn or not field:
        await state.clear()
        await message.answer("Партнёр не найден.", reply_markup=_requisites_kb())
        return
    if field == "user_id":
        try:
            value = int(value) if value else None
        except ValueError:
            await message.answer("Нужен числовой Telegram ID.")
            return
    if field == "stars_username":
        value = str(value).lstrip("@")
    if field in ("card_number", "card_number_tt"):
        value = str(value).replace(" ", "")
    if field == "code":
        value = re.sub(r"[^A-Za-z0-9_]", "", str(value)).upper()
    db.update_partner_field(partner_id, field, value)
    if field == "stars_session" and value:
        try:
            me = await start_star_session(str(value), f"partner:{ptn['code']}")
            extra = f" Подключен @{me.username}." if me and me.username else ""
        except Exception as e:
            extra = f" Сессия не запустилась: {e}"
        try:
            await message.delete()
        except Exception:
            pass
    else:
        extra = ""
    await state.clear()
    ptn = db.get_partner(partner_id)
    link = await _bot_link(ptn["code"])
    await message.answer(f"{tg_e('check')} Сохранено.{extra}\n\n" + _partner_text(ptn, link), reply_markup=_partner_kb(partner_id))


@router.callback_query(F.data.startswith("req_del:"))
async def req_del(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    partner_id = int(callback.data.split(":", 1)[1])
    ptn = db.get_partner(partner_id)
    db.delete_partner(partner_id)
    await callback.answer(f"Удалил {ptn['code']}" if ptn else "Удалил")
    await callback.message.edit_text(_requisites_text(), reply_markup=_requisites_kb())


def _partner_prices_text(ptn: dict) -> str:
    lines = [
        f"{tg_e('coin')} <b>Цены · {ptn['name']}</b>",
        "Пустое поле = берётся общая цена.",
        "",
    ]
    for t in sorted(db.get_tariffs(), key=_tariff_sort_key):
        ov = db.get_partner_price(ptn["id"], t["key"]) or {}
        price = ov.get("price") if ov.get("price") is not None else t["price"]
        usd = ov.get("price_usd") if ov.get("price_usd") is not None else (t.get("price_usd") or 0)
        stars = ov.get("price_stars") if ov.get("price_stars") is not None else (t.get("price_stars") or 0)
        mark = " *" if ov else ""
        lines.append(f"<b>{t['name']}</b>{mark}")
        lines.append(f"{price}₽ · ${usd} · {stars}⭐")
    return "\n".join(lines)


def _partner_prices_kb(partner_id: int):
    rows = []
    for t in sorted(db.get_tariffs(), key=_tariff_sort_key):
        rows.append([InlineKeyboardButton(
            text=TARIFF_SHORT.get(t["key"], t["name"]),
            callback_data=f"pp_tariff:{partner_id}:{t['key']}"
        )])
    rows.append([ibtn("В меню", "home", callback_data="go_main")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@router.callback_query(F.data == "partner_prices")
async def partner_prices(callback: CallbackQuery, state: FSMContext):
    ptn = db.get_partner_by_user(callback.from_user.id)
    if not ptn and callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    if not ptn:
        await callback.answer("Это кабинет партнёра.", show_alert=True)
        return
    await state.clear()
    await callback.message.edit_text(_partner_prices_text(ptn), reply_markup=_partner_prices_kb(ptn["id"]))
    await callback.answer()


@router.callback_query(F.data.startswith("pp_tariff:"))
async def pp_tariff(callback: CallbackQuery):
    _, partner_id, key = callback.data.split(":", 2)
    ptn = db.get_partner(int(partner_id))
    if not ptn or (callback.from_user.id != ptn.get("user_id") and callback.from_user.id not in ADMIN_IDS):
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    tariff = db.get_tariff(key)
    if not tariff:
        await callback.answer("Тариф не найден.", show_alert=True)
        return
    ov = db.get_partner_price(ptn["id"], key) or {}
    await callback.message.edit_text(
        f"<b>{tariff['name']}</b>\n"
        f"Карта: {ov.get('price') if ov.get('price') is not None else tariff['price']}₽\n"
        f"Крипта: ${ov.get('price_usd') if ov.get('price_usd') is not None else (tariff.get('price_usd') or 0)}\n"
        f"Stars: {ov.get('price_stars') if ov.get('price_stars') is not None else (tariff.get('price_stars') or 0)}",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [ibtn("Карта ₽", "wallet", callback_data=f"pp_field:{partner_id}:{key}:price")],
            [ibtn("Крипта $", "cryptobot", callback_data=f"pp_field:{partner_id}:{key}:price_usd")],
            [ibtn("Stars", "gift", callback_data=f"pp_field:{partner_id}:{key}:price_stars")],
            [ibtn("Назад", "down", callback_data="partner_prices")],
        ])
    )
    await callback.answer()


@router.callback_query(F.data.startswith("pp_field:"))
async def pp_field(callback: CallbackQuery, state: FSMContext):
    _, partner_id, key, field = callback.data.split(":", 3)
    ptn = db.get_partner(int(partner_id))
    if not ptn or (callback.from_user.id != ptn.get("user_id") and callback.from_user.id not in ADMIN_IDS):
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    await state.update_data(pp_partner_id=int(partner_id), pp_key=key, pp_field=field)
    await state.set_state(PartnerPriceState.waiting_price)
    await callback.message.edit_text("Напиши новую цену. /cancel — отмена")
    await callback.answer()


@router.message(PartnerPriceState.waiting_price)
async def pp_save(message: Message, state: FSMContext):
    data = await state.get_data()
    ptn = db.get_partner(data.get("pp_partner_id"))
    if not ptn or (message.from_user.id != ptn.get("user_id") and message.from_user.id not in ADMIN_IDS):
        return
    if (message.text or "") in ("/cancel", "/start"):
        await state.clear()
        await message.answer(_partner_prices_text(ptn), reply_markup=_partner_prices_kb(ptn["id"]))
        return
    field = data.get("pp_field")
    raw = (message.text or "").strip().replace(",", ".")
    try:
        value = float(raw) if field == "price_usd" else int(float(raw))
        if value <= 0:
            raise ValueError
    except ValueError:
        await message.answer("Нужно положительное число.")
        return
    db.set_partner_price(ptn["id"], data.get("pp_key"), field, value)
    await state.clear()
    await message.answer(f"{tg_e('check')} Цена обновлена.\n\n" + _partner_prices_text(ptn), reply_markup=_partner_prices_kb(ptn["id"]))


# ==================== MAIN ====================
async def main():
    # Запускаем Telethon
    _bind_star_handlers(telethon_client, "main")
    await telethon_client.start()
    me = await telethon_client.get_me()
    logger.info(f"Telethon запущен как: {me.first_name} (@{me.username}) id={me.id}")
    await start_configured_star_accounts()

    # Фоновые задачи
    asyncio.create_task(crypto_checker())
    asyncio.create_task(platega_checker())
    asyncio.create_task(star_purchase_scanner())
    asyncio.create_task(scheduled_reviews_worker())

    # chat_member не приходит по умолчанию — без него ссылку не отозвать после входа
    import sys
    import roulette_web
    roulette_service = await roulette_web.start(sys.modules[__name__])
    await dp.start_polling(
        bot,
        allowed_updates=["message", "callback_query", "chat_member", "chat_join_request", "my_chat_member"],
    )


if __name__ == "__main__":
    asyncio.run(main())
