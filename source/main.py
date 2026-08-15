import asyncio
import logging
import sqlite3
import os
from datetime import datetime, timedelta
from typing import Optional
from aiogram import Bot, Dispatcher, F, Router
from aiogram.types import (
    Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, FSInputFile)
from aiogram.enums import ParseMode, ContentType
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.storage.memory import MemoryStorage

# ==================== НАСТРОЙКИ ====================
BOT_TOKEN = "8291094837:AAGbjK3T-DrAPIWrM1HywXTiG5Py1dOPSjI"
ADMIN_IDS = [899943376]

# Каналы: тариф → channel_id
CHANNELS = {
    "caucasus":   -1003801269771,   # 🍑 Подвал Кавказа
    "russia":     -1004342119107,   # 🍆 Подвал России
    "chechnya":   -1004478182489,   # 🔥 Чечня
    "dagestan":   -1003530924179,   # 💦 Дагестан
    "ingushetia": -1004469088599,   # 🍒 Ингушетия
    "osetia":     -1004410847385,   # 🥵 Осетия / Грузия
}

SUPPORT_USERNAME = "Gps_support"
CARD_NUMBER = "2202208423992776"
LINK_COOLDOWN_SECONDS = 300
LINK_EXPIRE_SECONDS = 3600

logging.basicConfig(level=logging.INFO)

# ==================== БАЗА ДАННЫХ ====================
class Database:
    def __init__(self, db_name: str = "bot.db"):
        self.conn = sqlite3.connect(db_name, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.cursor = self.conn.cursor()
        self._migrate()

    def _column_exists(self, table: str, column: str) -> bool:
        self.cursor.execute(f"PRAGMA table_info({table})")
        return any(row["name"] == column for row in self.cursor.fetchall())

    def _migrate(self):
        # users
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

        # link_history + tariff_key
        self.cursor.executescript("""
            CREATE TABLE IF NOT EXISTS link_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                link TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                expires_at TIMESTAMP
            );
        """)
        if not self._column_exists("link_history", "tariff_key"):
            self.cursor.execute("ALTER TABLE link_history ADD COLUMN tariff_key TEXT")
            self.conn.commit()

        # broadcast_state
        self.cursor.executescript("""
            CREATE TABLE IF NOT EXISTS broadcast_state (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                enabled INTEGER DEFAULT 1
            );
        """)
        self.cursor.execute("INSERT OR IGNORE INTO broadcast_state (id, enabled) VALUES (1, 1)")
        self.conn.commit()

        # manual_payments + tariff_key
        self.cursor.executescript("""
            CREATE TABLE IF NOT EXISTS manual_payments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                photo_file_id TEXT,
                status TEXT DEFAULT 'PENDING',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                reviewed_at TIMESTAMP,
                reviewed_by INTEGER
            );
        """)
        if not self._column_exists("manual_payments", "tariff_key"):
            self.cursor.execute("ALTER TABLE manual_payments ADD COLUMN tariff_key TEXT")
            self.conn.commit()

        # tariffs
        self.cursor.executescript("""
            CREATE TABLE IF NOT EXISTS tariffs (
                key TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                price INTEGER NOT NULL
            );
        """)
        defaults = [
            ("caucasus", "🍑 Подвал Кавказа", 149),
            ("russia", "🍆 Подвал России", 199),
            ("chechnya", "🔥 Чечня", 149),
            ("dagestan", "💦 Дагестан", 149),
            ("ingushetia", "🍒 Ингушетия", 149),
            ("osetia", "🥵 Осетия / Грузия", 149),
        ]
        for key, name, price in defaults:
            self.cursor.execute(
                "INSERT OR IGNORE INTO tariffs (key, name, price) VALUES (?, ?, ?)",
                (key, name, price)
            )
            # Обновляем название даже у старых тарифов (чтобы эмодзи применились)
            self.cursor.execute(
                "UPDATE tariffs SET name = ? WHERE key = ?",
                (name, key)
            )
        self.conn.commit()

        # НОВАЯ таблица: купленные тарифы
        self.cursor.executescript("""
            CREATE TABLE IF NOT EXISTS user_tariffs (
                user_id INTEGER,
                tariff_key TEXT,
                PRIMARY KEY (user_id, tariff_key)
            );
        """)
        # Миграция старых пользователей (у кого paid = 1)
        self.cursor.execute("""
            INSERT OR IGNORE INTO user_tariffs (user_id, tariff_key)
            SELECT user_id, COALESCE(tariff_key, 'caucasus') FROM users WHERE paid = 1
        """)
        self.conn.commit()

    # ---------- Users ----------
    def add_user(self, user_id: int, username: str):
        self.cursor.execute(
            "INSERT OR IGNORE INTO users (user_id, username) VALUES (?, ?)",
            (user_id, username)
        )
        self.conn.commit()

    # ---------- Tariffs per user ----------
    def has_tariff(self, user_id: int, tariff_key: str) -> bool:
        self.cursor.execute(
            "SELECT 1 FROM user_tariffs WHERE user_id = ? AND tariff_key = ?",
            (user_id, tariff_key)
        )
        return self.cursor.fetchone() is not None

    def add_tariff(self, user_id: int, tariff_key: str):
        self.cursor.execute(
            "INSERT OR IGNORE INTO user_tariffs (user_id, tariff_key) VALUES (?, ?)",
            (user_id, tariff_key)
        )
        self.conn.commit()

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

    # ---------- Payments ----------
    def add_manual_payment(self, user_id: int, tariff_key: str, photo_file_id: str) -> int:
        self.cursor.execute(
            "INSERT INTO manual_payments (user_id, tariff_key, photo_file_id, status) VALUES (?, ?, ?, 'PENDING')",
            (user_id, tariff_key, photo_file_id)
        )
        self.conn.commit()
        return self.cursor.lastrowid

    def get_pending_payment_by_user(self, user_id: int) -> Optional[dict]:
        self.cursor.execute(
            "SELECT * FROM manual_payments WHERE user_id = ? AND status = 'PENDING' ORDER BY id DESC LIMIT 1",
            (user_id,)
        )
        row = self.cursor.fetchone()
        if not row:
            return None
        return dict(row)

    def has_pending_payment(self, user_id: int) -> bool:
        return self.get_pending_payment_by_user(user_id) is not None

    def approve_payment(self, payment_id: int, admin_id: int):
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
        if not row:
            return None
        return dict(row)

    # ---------- Tariffs ----------
    def get_tariffs(self) -> list[dict]:
        self.cursor.execute("SELECT * FROM tariffs")
        return [dict(row) for row in self.cursor.fetchall()]

    def get_tariff(self, key: str) -> Optional[dict]:
        self.cursor.execute("SELECT * FROM tariffs WHERE key = ?", (key,))
        row = self.cursor.fetchone()
        if not row:
            return None
        return dict(row)

    def update_tariff_price(self, key: str, price: int):
        self.cursor.execute("UPDATE tariffs SET price = ? WHERE key = ?", (price, key))
        self.conn.commit()

    def get_all_user_ids(self) -> list[int]:
        self.cursor.execute("SELECT user_id FROM users")
        return [row[0] for row in self.cursor.fetchall()]

db = Database()

# ==================== FSM ====================
class BroadcastState(StatesGroup):
    waiting_content = State()
    waiting_confirm = State()

class PaymentState(StatesGroup):
    waiting_screenshot = State()

class AdminSetPriceState(StatesGroup):
    waiting_price = State()
    
# ==================== КЛАВИАТУРЫ ====================
def main_menu_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="🛒 Купить доступ", callback_data="buy_access")],
        [InlineKeyboardButton(text="❓ Вопросы", callback_data="faq_spam")],
        [InlineKeyboardButton(text="📞 Поддержка", url=f"https://t.me/{SUPPORT_USERNAME}")]
    ])

def tariffs_kb(user_id: int):
    tariffs = db.get_tariffs()
    user_tariffs = db.get_user_tariffs(user_id)
    buttons = []
    for t in tariffs:
        bought = t['key'] in user_tariffs
        text = f"{'✅ ' if bought else ''}{t['name']} — {t['price']}₽"
        # Всегда позволяем покупать (для повторной покупки и новой ссылки)
        buttons.append([InlineKeyboardButton(text=text, callback_data=f"buy_tariff:{t['key']}")])
    buttons.append([InlineKeyboardButton(text="🔙 Назад", callback_data="go_main")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)

def admin_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="📢 Рассылка", callback_data="admin_broadcast")],
        [InlineKeyboardButton(text="⛔ Вкл/Выкл рассылку", callback_data="admin_toggle_broadcast")],
        [InlineKeyboardButton(text="💰 Изменить цены", callback_data="admin_setprice")],
        [InlineKeyboardButton(text="🔙 В меню", callback_data="go_main")]
    ])

def payment_admin_kb(payment_id: int):
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Подтвердить оплату", callback_data=f"approve_pay:{payment_id}"),
            InlineKeyboardButton(text="❌ Отклонить", callback_data=f"reject_pay:{payment_id}")
        ]
    ])

def broadcast_confirm_kb():
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="✅ Разослать всем", callback_data="broadcast_send")],
        [InlineKeyboardButton(text="❌ Отменить", callback_data="broadcast_cancel")]
    ])

# ==================== BOT SETUP ====================
bot = Bot(token=BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
storage = MemoryStorage()
dp = Dispatcher(storage=storage)
router = Router()
dp.include_router(router)

# ==================== HANDLERS ====================
@router.message(CommandStart())
async def cmd_start(message: Message):
    user = message.from_user
    db.add_user(user.id, user.username or user.full_name)
    await message.answer("👋 Добро пожаловать! Выберите действие:", reply_markup=main_menu_kb())

@router.callback_query(F.data == "go_main")
async def go_main(callback: CallbackQuery):
    await callback.message.edit_text("👋 Главное меню. Выберите действие:", reply_markup=main_menu_kb())
    await callback.answer()

# ==================== ВОПРОСЫ (спам-блок) ====================
@router.callback_query(F.data == "faq_spam")
async def faq_spam(callback: CallbackQuery):
    await callback.message.edit_text(
        "❓ <b>Частые вопросы</b>\n\n"
        "Если у вас <b>спам-блок</b> в Telegram:\n"
        "• Подождите 24 часа после регистрации аккаунта\n"
        "• Напишите напрямую в поддержку — кнопка ниже\n"
        "• Попробуйте открыть ссылку через VPN или с другого аккаунта\n\n"
        "Если бот не отвечает на сообщения — напишите в поддержку вручную.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📞 Написать в поддержку", url=f"https://t.me/{SUPPORT_USERNAME}")],
            [InlineKeyboardButton(text="🔙 Назад", callback_data="go_main")]
        ])
    )
    await callback.answer()

# ==================== ВЫБОР ТАРИФА ====================
@router.callback_query(F.data == "buy_access")
async def buy_access(callback: CallbackQuery):
    await callback.message.edit_text(
        "🛒 <b>Выберите тариф:</b>\n(✅ — уже куплено, можно купить повторно для новой ссылки)",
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

    await state.update_data(tariff_key=tariff_key, tariff_price=tariff["price"], tariff_name=tariff["name"])
    await callback.message.edit_text(
        f"🛒 <b>{tariff['name']}</b>\n"
        f"💰 Цена: <b>{tariff['price']} ₽</b>\n\n"
        f"💳 <b>Реквизиты для оплаты:</b>\n"
        f"<code>{CARD_NUMBER}</code>\n\n"
        f"1️⃣ Переведите <b>{tariff['price']} ₽</b> на указанную карту\n"
        f"2️⃣ Сделайте скриншот перевода\n"
        f"3️⃣ Нажмите кнопку \"Отправить скриншот\" ниже\n\n"
        f"❗ После проверки админом вам откроется доступ.",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="📷 Отправить скриншот перевода", callback_data="send_screenshot")],
            [InlineKeyboardButton(text="🔙 Назад", callback_data="buy_access")]
        ])
    )
    await callback.answer()

# ==================== РУЧНАЯ ОПЛАТА ====================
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
            [InlineKeyboardButton(text="🔙 Отмена", callback_data="go_main")]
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

    if db.has_pending_payment(user.id):
        await state.clear()
        await message.answer(
            "⏳ Вы уже отправили скриншот. Ожидайте проверки администратора.",
            reply_markup=main_menu_kb()
        )
        return

    tariff_name = data.get("tariff_name", "Неизвестно")
    tariff_price = data.get("tariff_price", "?")
    payment_id = db.add_manual_payment(user.id, tariff_key, photo.file_id)

    user_info = f"@{user.username}" if user.username else f"ID: {user.id}"
    caption = (
        f"💰 <b>Новая заявка на оплату!</b>\n\n"
        f"Пользователь: {user_info}\n"
        f"ID: <code>{user.id}</code>\n"
        f"Тариф: <b>{tariff_name}</b>\n"
        f"Сумма: {tariff_price} ₽\n"
        f"Заявка #{payment_id}"
    )
    for admin_id in ADMIN_IDS:
        try:
            await bot.send_photo(
                chat_id=admin_id,
                photo=photo.file_id,
                caption=caption,
                reply_markup=payment_admin_kb(payment_id)
            )
        except Exception as e:
            logging.error(f"Не удалось отправить скрин админу {admin_id}: {e}")

    await state.clear()
    await message.answer(
        "✅ <b>Скриншот отправлен на проверку!</b>\n\n"
        "Ожидайте подтверждения от администратора.\n"
        "Обычно проверка занимает несколько минут.",
        reply_markup=main_menu_kb()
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
        await message.answer("❌ Действие отменено.", reply_markup=main_menu_kb())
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
    db.add_tariff(payment["user_id"], tariff_key)

    # Удаляем старую запись о ссылке, чтобы при повторной покупке можно было получить новую
    db.delete_link_history(payment["user_id"], tariff_key)

    try:
        await bot.send_message(
            payment["user_id"],
            "✅ <b>Ваш платеж подтвержден!</b>\n\n"
            "Нажмите кнопку ниже, чтобы получить одноразовую ссылку на канал.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔗 Получить ссылку", callback_data=f"get_link_for:{tariff_key}")],
                [InlineKeyboardButton(text="🏠 В меню", callback_data="go_main")]
            ])
        )
    except Exception as e:
        logging.error(f"Не удалось уведомить пользователя {payment['user_id']}: {e}")

    await callback.message.edit_caption(
        caption=callback.message.caption + "\n\n✅ <b>ПОДТВЕРЖДЕНО</b> админом",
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
            "❌ <b>Ваш платеж отклонен.</b>\n\n"
            "Возможные причины:\n"
            "• Сумма перевода не совпадает\n"
            "• Скриншот нечитаемый или поддельный\n"
            "• Перевод не найден\n\n"
            "Если вы считаете, что произошла ошибка — обратитесь в поддержку.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🔄 Попробовать снова", callback_data="buy_access")],
                [InlineKeyboardButton(text="📞 Поддержка", url=f"https://t.me/{SUPPORT_USERNAME}")]
            ])
        )
    except Exception as e:
        logging.error(f"Не удалось уведомить пользователя {payment['user_id']}: {e}")

    await callback.message.edit_caption(
        caption=callback.message.caption + "\n\n❌ <b>ОТКЛОНЕНО</b> админом",
        reply_markup=None
    )
    await callback.answer("❌ Оплата отклонена.", show_alert=True)

# ==================== ПОЛУЧЕНИЕ ССЫЛКИ ====================
@router.callback_query(F.data.startswith("get_link_for:"))
async def get_link_for(callback: CallbackQuery):
    tariff_key = callback.data.split(":", 1)[1]
    await send_link(callback, callback.from_user.id, tariff_key)
    await callback.answer()

async def send_link(callback: CallbackQuery, user_id: int, tariff_key: str):
    if db.is_link_used_for_tariff(user_id, tariff_key):
        await callback.answer("❌ Ссылка на этот канал уже выдана! Обратитесь в поддержку.", show_alert=True)
        return

    channel_id = CHANNELS.get(tariff_key)
    if not channel_id:
        await callback.answer("❌ Канал не найден.", show_alert=True)
        return

    last = db.get_last_link_time(user_id)
    now = datetime.now()
    if last and (now - last).total_seconds() < LINK_COOLDOWN_SECONDS:
        wait = int(LINK_COOLDOWN_SECONDS - (now - last).total_seconds())
        await callback.answer(f"⏳ Подождите еще {wait} сек.", show_alert=True)
        return

    try:
        link = await bot.create_chat_invite_link(
            chat_id=channel_id,
            member_limit=1,
            expire_date=now + timedelta(seconds=LINK_EXPIRE_SECONDS)
        )
        db.add_link_history(user_id, tariff_key, link.invite_link, now + timedelta(seconds=LINK_EXPIRE_SECONDS))
        tariff = db.get_tariff(tariff_key)
        name = tariff["name"] if tariff else "канал"
        await callback.message.edit_text(
            f"🔗 <b>Ваша ссылка на {name}:</b>\n{link.invite_link}\n\n"
            f"⏳ Действительна 1 час, одноразовая.",
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[
                [InlineKeyboardButton(text="🏠 В меню", callback_data="go_main")]
            ])
        )
    except Exception as e:
        logging.exception("Ошибка создания ссылки")
        await callback.answer(f"❌ Ошибка: {e}", show_alert=True)

# ==================== АДМИН: /tell ====================
@router.message(Command("tell"))
async def cmd_tell(message: Message):
    if message.from_user.id not in ADMIN_IDS:
        return
    parts = message.text.split(maxsplit=2)
    if len(parts) < 3:
        await message.answer(
            "ℹ Использование: <code>/tell &lt;user_id&gt; &lt;текст&gt;</code>\n\n"
            "Пример:\n<code>/tell 123456789 Привет, твой платеж принят!</code>"
        )
        return
    try:
        target_id = int(parts[1])
    except ValueError:
        await message.answer("❌ ID должен быть числом.")
        return
    text = parts[2]
    try:
        await bot.send_message(target_id, text)
        await message.answer(f"✅ Сообщение отправлено пользователю <code>{target_id}</code>")
    except Exception as e:
        await message.answer(f"❌ Не удалось отправить: {e}")

# ==================== АДМИН: СКАЧАТЬ БД ====================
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

# ==================== АДМИН: РАССЫЛКА ====================
@router.message(Command("admin"))
async def cmd_admin(message: Message):
    if message.from_user.id not in ADMIN_IDS:
        return
    await message.answer("🔧 Админ-панель:", reply_markup=admin_kb())

@router.callback_query(F.data == "admin_broadcast")
async def admin_broadcast(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    await callback.message.edit_text(
        "📢 <b>Режим рассылки</b>\n\n"
        "Отправьте мне сообщение (текст, фото, видео, гиф или документ).\n"
        "Я покажу предпросмотр, и вы сможете разослать его всем пользователям.\n\n"
        "Для отмены: /cancel",
        reply_markup=InlineKeyboardMarkup(inline_keyboard=[
            [InlineKeyboardButton(text="🔙 Отмена", callback_data="go_main")]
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

    broadcast_data = {
        "content_type": message.content_type,
        "caption": message.caption or message.text or "",
    }

    if message.content_type == ContentType.TEXT:
        broadcast_data["text"] = message.text
        await message.answer(
            "👁 <b>Предпросмотр рассылки:</b>\n\n"
            f"{message.text}\n\n"
            "Разослать это сообщение всем пользователям?",
            reply_markup=broadcast_confirm_kb(),
            parse_mode=ParseMode.HTML
        )
    elif message.content_type == ContentType.PHOTO:
        broadcast_data["file_id"] = message.photo[-1].file_id
        await message.answer_photo(
            photo=message.photo[-1].file_id,
            caption=f"👁 <b>Предпросмотр рассылки:</b>\n\n{broadcast_data['caption']}\n\nРазослать это сообщение всем пользователям?",
            reply_markup=broadcast_confirm_kb(),
            parse_mode=ParseMode.HTML
        )
    elif message.content_type == ContentType.VIDEO:
        broadcast_data["file_id"] = message.video.file_id
        await message.answer_video(
            video=message.video.file_id,
            caption=f"👁 <b>Предпросмотр рассылки:</b>\n\n{broadcast_data['caption']}\n\nРазослать это сообщение всем пользователям?",
            reply_markup=broadcast_confirm_kb(),
            parse_mode=ParseMode.HTML
        )
    elif message.content_type == ContentType.ANIMATION:
        broadcast_data["file_id"] = message.animation.file_id
        await message.answer_animation(
            animation=message.animation.file_id,
            caption=f"👁 <b>Предпросмотр рассылки:</b>\n\n{broadcast_data['caption']}\n\nРазослать это сообщение всем пользователям?",
            reply_markup=broadcast_confirm_kb(),
            parse_mode=ParseMode.HTML
        )
    elif message.content_type == ContentType.DOCUMENT:
        broadcast_data["file_id"] = message.document.file_id
        await message.answer_document(
            document=message.document.file_id,
            caption=f"👁 <b>Предпросмотр рассылки:</b>\n\n{broadcast_data['caption']}\n\nРазослать это сообщение всем пользователям?",
            reply_markup=broadcast_confirm_kb(),
            parse_mode=ParseMode.HTML
        )
    else:
        await message.answer(
            "❌ Этот тип контента не поддерживается для рассылки.\n"
            "Поддерживаются: текст, фото, видео, гиф, документы.\n"
            "Попробуйте снова или /cancel"
        )
        return

    await state.update_data(broadcast=broadcast_data)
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
    broadcast = data.get("broadcast")
    if not broadcast:
        await callback.answer("❌ Данные рассылки утеряны.", show_alert=True)
        return

    if not db.is_broadcast_enabled():
        await callback.message.edit_text("⛔ Рассылка отключена.", reply_markup=admin_kb())
        await state.clear()
        return

    user_ids = db.get_all_user_ids()
    sent = 0
    failed = 0
    content_type = broadcast["content_type"]
    caption = broadcast["caption"]
    file_id = broadcast.get("file_id")

    for uid in user_ids:
        try:
            if content_type == ContentType.TEXT:
                await bot.send_message(uid, broadcast.get("text", caption), parse_mode=ParseMode.HTML)
            elif content_type == ContentType.PHOTO:
                await bot.send_photo(uid, photo=file_id, caption=caption, parse_mode=ParseMode.HTML)
            elif content_type == ContentType.VIDEO:
                await bot.send_video(uid, video=file_id, caption=caption, parse_mode=ParseMode.HTML)
            elif content_type == ContentType.ANIMATION:
                await bot.send_animation(uid, animation=file_id, caption=caption, parse_mode=ParseMode.HTML)
            elif content_type == ContentType.DOCUMENT:
                await bot.send_document(uid, document=file_id, caption=caption, parse_mode=ParseMode.HTML)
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

# ==================== АДМИН: ИЗМЕНЕНИЕ ЦЕН ====================
@router.callback_query(F.data == "admin_setprice")
async def admin_setprice(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    tariffs = db.get_tariffs()
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=f"{t['name']} — {t['price']}₽", callback_data=f"setprice_tariff:{t['key']}")]
        for t in tariffs
    ] + [[InlineKeyboardButton(text="🔙 Назад", callback_data="go_admin")]])
    await callback.message.edit_text("💰 <b>Выберите тариф для изменения цены:</b>", reply_markup=kb)
    await callback.answer()

@router.callback_query(F.data == "go_admin")
async def go_admin(callback: CallbackQuery):
    if callback.from_user.id not in ADMIN_IDS:
        await callback.answer("❌ Нет доступа.", show_alert=True)
        return
    await callback.message.edit_text("🔧 Админ-панель:", reply_markup=admin_kb())
    await callback.answer()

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
    await state.update_data(setprice_key=tariff_key)
    await callback.message.edit_text(
        f"💰 <b>{tariff['name']}</b>\n"
        f"Текущая цена: <b>{tariff['price']} ₽</b>\n\n"
        f"Введите новую цену (только число):\n"
        f"Для отмены: /cancel"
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
    if not tariff_key:
        await state.clear()
        await message.answer("❌ Ошибка состояния.", reply_markup=admin_kb())
        return
    try:
        new_price = int(message.text.strip())
        if new_price < 1:
            raise ValueError
    except ValueError:
        await message.answer("❌ Введите корректное положительное число.")
        return
    db.update_tariff_price(tariff_key, new_price)
    tariff = db.get_tariff(tariff_key)
    await state.clear()
    await message.answer(
        f"✅ Цена обновлена!\n\n"
        f"📦 <b>{tariff['name']}</b>\n"
        f"💰 Новая цена: <b>{tariff['price']} ₽</b>",
        reply_markup=admin_kb()
    )

# ==================== MAIN ====================
async def main():
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
