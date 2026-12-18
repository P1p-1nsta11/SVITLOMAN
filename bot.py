import asyncio
import logging
import os
import time as pytime
from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

import aiohttp
import aiosqlite
from aiohttp import web
from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    LabeledPrice,
    MenuButtonWebApp,
    Message,
    PreCheckoutQuery,
    ReplyKeyboardMarkup,
    WebAppInfo,
)

# Краще задати BOT_TOKEN у змінних середовища (Environment Variables) на хостингу,
# але залишив fallback для зручності
BOT_TOKEN = os.getenv("BOT_TOKEN", "9212989849:AAHZg8bZA8QI0FXaJYGq9CUjfk3w36CgpR0")
WEB_APP_URL = os.getenv("WEB_APP_URL", "https://svitloalert.netlify.app").rstrip("/")
DB_PATH = os.getenv("DB_PATH", "power_bot.db")
PORT = int(os.getenv("PORT", 10000))
KYIV_TZ = ZoneInfo("Europe/Kyiv")

REGION_SOURCES: dict[str, list[str]] = {
    "kyiv": [
        "https://raw.githubusercontent.com/uapowerguardkit/outage-data-ua/main/data/kyiv.json",
    ],
    "kyiv-region": [
        "https://raw.githubusercontent.com/uapowerguardkit/outage-data-ua/main/data/kyiv-region.json",
    ],
    "dnipro-region": [
        "https://raw.githubusercontent.com/uapowerguardkit/outage-data-ua/main/data/dnipro-region.json",
    ],
    "odesa-region": [
        "https://raw.githubusercontent.com/uapowerguardkit/outage-data-ua/main/data/odesa-region.json",
    ],
    "donetsk-region": [
        "https://raw.githubusercontent.com/uapowerguardkit/outage-data-ua/main/data/donetsk-region.json",
    ],
    "lviv-region": [
        "https://raw.githubusercontent.com/yaroslav2901/OE_OUTAGE_DATA/main/data/lviv.json",
    ],
    "ivano-frankivsk-region": [
        "https://raw.githubusercontent.com/yaroslav2901/OE_OUTAGE_DATA/main/data/ivano-frankivsk.json",
    ],
    "khmelnytskyi-region": [
        "https://raw.githubusercontent.com/yaroslav2901/OE_OUTAGE_DATA/main/data/khmelnytskyi.json",
    ],
    "ternopil-region": [
        "https://raw.githubusercontent.com/yaroslav2901/OE_OUTAGE_DATA/main/data/ternopil.json",
    ],
    "chernihiv-region": [
        "https://raw.githubusercontent.com/yaroslav2901/OE_OUTAGE_DATA/main/data/chernihiv.json",
    ],
    "zakarpattia-region": [
        "https://raw.githubusercontent.com/yaroslav2901/OE_OUTAGE_DATA/main/data/zakarpattia.json",
    ],
    "zaporizhzhia-region": [
        "https://raw.githubusercontent.com/yaroslav2901/OE_OUTAGE_DATA/main/data/zaporizhzhia.json",
    ],
    "zhytomyr-region": [
        "https://raw.githubusercontent.com/yaroslav2901/OE_OUTAGE_DATA/main/data/zhytomyr.json",
    ],
    "poltava-region": [
        "https://raw.githubusercontent.com/yaroslav2901/OE_OUTAGE_DATA/main/data/poltava.json",
    ],
    "rivne-region": [
        "https://raw.githubusercontent.com/yaroslav2901/OE_OUTAGE_DATA/main/data/rivne.json",
    ],
    "kharkiv-region": [
        "https://raw.githubusercontent.com/yaroslav2901/OE_OUTAGE_DATA/main/data/kharkiv.json",
    ],
    "cherkasy-region": [
        "https://raw.githubusercontent.com/yaroslav2901/OE_OUTAGE_DATA/main/data/cherkasy.json",
    ],
}

# Простий TTL-кеш для зовнішніх JSON (5 хв), щоб не долбити GitHub щохвилини
_JSON_CACHE: dict[str, tuple[float, dict]] = {}
_CACHE_TTL_SEC = 300

logging.basicConfig(level=logging.INFO)
router = Router()

TEXTS = {
    "uk": {
        "choose_lang": "Оберіть мову / Выберите язык / Choose language:",
        "lang_saved": "Мову збережено: Українська",
        "main_menu": "<b>SVITLO.ALERT</b> — головне меню:",
        "btn_app": "📱 Відкрити Mini App",
        "btn_grid": "⊞ Сітка",
        "btn_schedule": "📅 Графік зараз",
        "btn_places": "📍 Мої місця",
        "btn_add_place": "➕ Додати місце",
        "btn_donate": "💛 Донат",
        "btn_lang": "🌐 Мова",
        "open_app_msg": "Запускай <b>SVITLO.ALERT</b> у форматі Mini App:",
        "no_places": "Немає збережених місць. Натисни «➕ Додати місце».",
        "pick_place_schedule": "Обери місце, щоб подивитись графік:",
        "places_title": "Збережені місця:\n\n",
        "place_item": "• <b>{name}</b> — черга <code>{queue}</code>",
        "del_place": "🗑 Видалити «{name}»",
        "place_deleted": "Місце видалено.",
        "ask_name": "Назва місця (наприклад: <i>Дім</i>, <i>Робота</i>):",
        "ask_queue": "Черга / група (наприклад: <code>1.1</code> або <code>4.2</code>):",
        "bad_queue": "Введи чергу у форматі на кшталт <code>1.1</code>.",
        "place_saved": "Додано місце <b>{name}</b> (черга <code>{queue}</code>).",
        "status_on": "🟢 Зараз світло <b>є</b>",
        "status_off": "🔴 Зараз світла <b>немає</b>",
        "status_maybe": "🟡 Можливе відключення",
        "next_off": "Наступне вимкнення: <b>{t}</b>",
        "next_on": "Наступне включення: <b>{t}</b>",
        "no_more_events": "Більше подій за графіком на сьогодні немає.",
        "schedule_header": "📍 <b>{name}</b> (черга <code>{queue}</code>)\n{status}\n{next_info}\n\n<b>Розклад на сьогодні:</b>",
        "grid_header": "⊞ <b>Сітка {day_label}</b> · <b>{name}</b> (черга <code>{queue}</code>)\n{status}\n\n",
        "grid_legend": "\n🟩 є · 🟥 немає · 🟨 можливе",
        "slot_off": "• {start} – {end} — 🔴 без світла",
        "slot_on": "• {start} – {end} — 🟢 зі світлом",
        "slot_maybe": "• {start} – {end} — 🟡 можливе",
        "event_off": "🔴 <b>{name}</b> (черга <code>{queue}</code>): за графіком вимкнули світло ({t}).",
        "event_on": "🟢 <b>{name}</b> (черга <code>{queue}</code>): за графіком увімкнули світло ({t}).",
        "donate_choose": "Підтримати SVITLO.ALERT (Telegram Stars):",
        "donate_title": "Донат на SVITLO.ALERT",
        "donate_desc": "Підтримка роботи та хостингу бота графіків відключень",
        "donate_thanks": "Дякую за донат! ❤️",
    },
    "ru": {
        "choose_lang": "Оберіть мову / Выберите язык / Choose language:",
        "lang_saved": "Язык сохранён: Русский",
        "main_menu": "<b>SVITLO.ALERT</b> — главное меню:",
        "btn_app": "📱 Открыть Mini App",
        "btn_grid": "⊞ Сетка",
        "btn_schedule": "📅 График сейчас",
        "btn_places": "📍 Мои места",
        "btn_add_place": "➕ Добавить место",
        "btn_donate": "💛 Донат",
        "btn_lang": "🌐 Язык",
        "open_app_msg": "Открывай <b>SVITLO.ALERT</b> в формате Mini App:",
        "no_places": "Нет сохранённых мест. Нажми «➕ Добавить место».",
        "pick_place_schedule": "Выбери место, чтобы посмотреть график:",
        "places_title": "Сохранённые места:\n\n",
        "place_item": "• <b>{name}</b> — очередь <code>{queue}</code>",
        "del_place": "🗑 Удалить «{name}»",
        "place_deleted": "Место удалено.",
        "ask_name": "Название места (например: <i>Дом</i>, <i>Работа</i>):",
        "ask_queue": "Очередь / группа (например: <code>1.1</code> или <code>4.2</code>):",
        "bad_queue": "Введи очередь в формате вроде <code>1.1</code>.",
        "place_saved": "Добавлено место <b>{name}</b> (очередь <code>{queue}</code>).",
        "status_on": "🟢 Сейчас свет <b>есть</b>",
        "status_off": "🔴 Сейчас света <b>нет</b>",
        "status_maybe": "🟡 Возможное отключение",
        "next_off": "Следующее отключение: <b>{t}</b>",
        "next_on": "Следующее включение: <b>{t}</b>",
        "no_more_events": "Больше событий по графику на сегодня нет.",
        "schedule_header": "📍 <b>{name}</b> (очередь <code>{queue}</code>)\n{status}\n{next_info}\n\n<b>Расписание на сегодня:</b>",
        "grid_header": "⊞ <b>Сетка {day_label}</b> · <b>{name}</b> (очередь <code>{queue}</code>)\n{status}\n\n",
        "grid_legend": "\n🟩 есть · 🟥 нет · 🟨 возможно",
        "slot_off": "• {start} – {end} — 🔴 без света",
        "slot_on": "• {start} – {end} — 🟢 со светом",
        "slot_maybe": "• {start} – {end} — 🟡 возможно",
        "event_off": "🔴 <b>{name}</b> (очередь <code>{queue}</code>): по графику выключили свет ({t}).",
        "event_on": "🟢 <b>{name}</b> (очередь <code>{queue}</code>): по графику включили свет ({t}).",
        "donate_choose": "Поддержать SVITLO.ALERT (Telegram Stars):",
        "donate_title": "Донат на SVITLO.ALERT",
        "donate_desc": "Поддержка работы и хостинга бота графиков отключений",
        "donate_thanks": "Спасибо за донат! ❤️",
    },
    "en": {
        "choose_lang": "Оберіть мову / Выберите язык / Choose language:",
        "lang_saved": "Language saved: English",
        "main_menu": "<b>SVITLO.ALERT</b> — main menu:",
        "btn_app": "📱 Open Mini App",
        "btn_grid": "⊞ Grid",
        "btn_schedule": "📅 Schedule Now",
        "btn_places": "📍 My Places",
        "btn_add_place": "➕ Add Place",
        "btn_donate": "💛 Donate",
        "btn_lang": "🌐 Language",
        "open_app_msg": "Launch <b>SVITLO.ALERT</b> Mini App:",
        "no_places": "No saved places yet. Tap «➕ Add Place».",
        "pick_place_schedule": "Choose a place to view the schedule:",
        "places_title": "Saved places:\n\n",
        "place_item": "• <b>{name}</b> — queue <code>{queue}</code>",
        "del_place": "🗑 Delete «{name}»",
        "place_deleted": "Place deleted.",
        "ask_name": "Place name (e.g., <i>Home</i>, <i>Work</i>):",
        "ask_queue": "Queue / group (e.g., <code>1.1</code> or <code>4.2</code>):",
        "bad_queue": "Enter a queue like <code>1.1</code>.",
        "place_saved": "Added place <b>{name}</b> (queue <code>{queue}</code>).",
        "status_on": "🟢 Power is currently <b>ON</b>",
        "status_off": "🔴 Power is currently <b>OFF</b>",
        "status_maybe": "🟡 Possible outage",
        "next_off": "Next outage: <b>{t}</b>",
        "next_on": "Next restoration: <b>{t}</b>",
        "no_more_events": "No more scheduled events for today.",
        "schedule_header": "📍 <b>{name}</b> (queue <code>{queue}</code>)\n{status}\n{next_info}\n\n<b>Today's schedule:</b>",
        "grid_header": "⊞ <b>{day_label} Grid</b> · <b>{name}</b> (queue <code>{queue}</code>)\n{status}\n\n",
        "grid_legend": "\n🟩 on · 🟥 off · 🟨 maybe",
        "slot_off": "• {start} – {end} — 🔴 power off",
        "slot_on": "• {start} – {end} — 🟢 power on",
        "slot_maybe": "• {start} – {end} — 🟡 possible",
        "event_off": "🔴 <b>{name}</b> (queue <code>{queue}</code>): scheduled power outage ({t}).",
        "event_on": "🟢 <b>{name}</b> (queue <code>{queue}</code>): scheduled power restored ({t}).",
        "donate_choose": "Support SVITLO.ALERT (Telegram Stars):",
        "donate_title": "Donate to SVITLO.ALERT",
        "donate_desc": "Support hosting and development of the power schedule bot",
        "donate_thanks": "Thanks for the donation! ❤️",
    },
}


class AddPlaceState(StatesGroup):
    name = State()
    queue = State()


def now_kyiv() -> datetime:
    return datetime.now(KYIV_TZ).replace(tzinfo=None)


async def init_db() -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                lang TEXT NOT NULL DEFAULT 'uk'
            )
            """
        )
        await db.execute(
            """
            CREATE TABLE IF NOT EXISTS places (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                queue_code TEXT NOT NULL,
                last_state TEXT
            )
            """
        )
        await db.commit()


async def get_lang(user_id: int) -> str:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT lang FROM users WHERE user_id = ?", (user_id,))
        row = await cur.fetchone()
        return row[0] if row else "uk"


async def set_lang(user_id: int, lang: str) -> None:
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            """
            INSERT INTO users (user_id, lang) VALUES (?, ?)
            ON CONFLICT(user_id) DO UPDATE SET lang = excluded.lang
            """,
            (user_id, lang),
        )
        await db.commit()


def lang_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🇺🇦 Українська", callback_data="lang:uk"),
                InlineKeyboardButton(text="🇷🇺 Русский", callback_data="lang:ru"),
                InlineKeyboardButton(text="🇬🇧 English", callback_data="lang:en"),
            ]
        ]
    )


def main_kb(lang: str) -> ReplyKeyboardMarkup:
    t = TEXTS[lang]
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text=t["btn_app"], web_app=WebAppInfo(url=WEB_APP_URL))],
            [KeyboardButton(text=t["btn_grid"]), KeyboardButton(text=t["btn_schedule"])],
            [KeyboardButton(text=t["btn_places"]), KeyboardButton(text=t["btn_add_place"])],
            [KeyboardButton(text=t["btn_donate"]), KeyboardButton(text=t["btn_lang"])],
        ],
        resize_keyboard=True,
    )


def mini_app_inline_kb(lang: str) -> InlineKeyboardMarkup:
    t = TEXTS[lang]
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=t["btn_app"], web_app=WebAppInfo(url=WEB_APP_URL))]
        ]
    )


def donate_kb() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="⭐ 50", callback_data="donate:50"),
                InlineKeyboardButton(text="⭐ 150", callback_data="donate:150"),
                InlineKeyboardButton(text="⭐ 500", callback_data="donate:500"),
            ]
        ]
    )


async def _fetch_cached_json(url: str) -> dict | None:
    now_ts = pytime.monotonic()
    cached = _JSON_CACHE.get(url)
    if cached and (now_ts - cached[0]) < _CACHE_TTL_SEC:
        return cached[1]

    try:
        timeout = aiohttp.ClientTimeout(total=6)
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(url) as resp:
                if resp.status != 200:
                    return None
                data = await resp.json(content_type=None)
                if isinstance(data, dict):
                    _JSON_CACHE[url] = (now_ts, data)
                    return data
    except Exception:
        return None
    return None


def _fallback_slots(day: datetime) -> list[tuple[datetime, datetime, str]]:
    base = day.replace(hour=0, minute=0, second=0, microsecond=0)
    raw = [
        (time(0, 0), time(8, 0), "on"),
        (time(8, 0), time(12, 0), "off"),
        (time(12, 0), time(18, 0), "on"),
        (time(18, 0), time(22, 0), "off"),
        (time(22, 0), time(23, 59), "on"),
    ]
    return [
        (
            datetime.combine(base.date(), s),
            datetime.combine(base.date(), e) + (timedelta(minutes=1) if e == time(23, 59) else timedelta(0)),
            st,
        )
        for s, e, st in raw
    ]


# Повертає список інтервалів на день: (start_dt, end_dt, state: "on" | "off" | "maybe")
async def get_schedule_for_queue(
    queue_code: str, day: datetime, region: str = "kyiv-region"
) -> list[tuple[datetime, datetime, str]]:
    base = day.replace(hour=0, minute=0, second=0, microsecond=0)
    group_key = f"GPV{queue_code.strip()}"
    hours_map = None

    for url in REGION_SOURCES.get(region, []):
        data = await _fetch_cached_json(url)
        if not data:
            continue

        fact_data = (data.get("fact") or {}).get("data") or {}
        for ts_str, groups in fact_data.items():
            try:
                d = datetime.fromtimestamp(int(ts_str), tz=KYIV_TZ).replace(tzinfo=None)
            except Exception:
                continue
            if d.year == base.year and d.month == base.month and d.day == base.day:
                if isinstance(groups, dict) and isinstance(groups.get(group_key), dict):
                    hours_map = groups[group_key]
                    break

        if not hours_map:
            preset_group = ((data.get("preset") or {}).get("data") or {}).get(group_key) or {}
            weekday_key = "7" if base.weekday() == 6 else str(base.weekday() + 1)
            if isinstance(preset_group, dict) and isinstance(preset_group.get(weekday_key), dict):
                hours_map = preset_group[weekday_key]

        if hours_map:
            break

    if not isinstance(hours_map, dict):
        return _fallback_slots(day)

    slots: list[tuple[datetime, datetime, str]] = []
    for h in range(1, 25):
        raw_val = str(hours_map.get(str(h), "yes")).lower()
        if raw_val == "no":
            state = "off"
        elif raw_val in {"maybe", "first", "second"}:
            state = "maybe"
        else:
            state = "on"

        start_dt = base + timedelta(hours=h - 1)
        end_dt = base + timedelta(hours=h)
        if slots and slots[-1][2] == state:
            prev_s, _, prev_st = slots[-1]
            slots[-1] = (prev_s, end_dt, prev_st)
        else:
            slots.append((start_dt, end_dt, state))

    return slots or _fallback_slots(day)


def slots_to_hour_grid(slots: list[tuple[datetime, datetime, str]]) -> list[dict]:
    grid = []
    for h in range(24):
        state = "on"
        for s, e, st in slots:
            s_h = s.hour
            e_h = 24 if (e.date() > s.date() and e.hour == 0) else e.hour
            if s_h <= h < e_h:
                state = st
                break
        grid.append({"hour": h, "label": f"{h:02d}:00", "state": state, "on": state == "on"})
    return grid


def format_grid_text(name: str, queue_code: str, lang: str, slots: list[tuple[datetime, datetime, str]], day_key: str) -> str:
    t = TEXTS[lang]
    now = now_kyiv()
    state, _, _ = evaluate_power_now(slots, now)
    status_line = t["status_on"] if state == "on" else (t["status_maybe"] if state == "maybe" else t["status_off"])

    day_labels = {
        "uk": {"today": "сьогодні", "tomorrow": "завтра"},
        "ru": {"today": "сегодня", "tomorrow": "завтра"},
        "en": {"today": "today", "tomorrow": "tomorrow"},
    }
    day_label = day_labels.get(lang, day_labels["uk"]).get(day_key, day_key)

    grid = slots_to_hour_grid(slots)
    blocks = []
    for row_start in range(0, 24, 6):
        row = grid[row_start : row_start + 6]
        icons = "".join("🟩" if c["state"] == "on" else ("🟨" if c["state"] == "maybe" else "🟥") for c in row)
        blocks.append(f"<code>{row_start:02d}–{row_start + 5:02d}</code> {icons}")

    return t["grid_header"].format(day_label=day_label, name=name, queue=queue_code, status=status_line) + "\n".join(blocks) + t["grid_legend"]


def evaluate_power_now(
    slots: list[tuple[datetime, datetime, str]], now: datetime
) -> tuple[str | None, str | None, datetime | None]:
    current_state = None
    for idx, (start, end, state) in enumerate(slots):
        if start <= now < end:
            current_state = state
            for next_start, _, next_state in slots[idx + 1 :]:
                if next_state != state:
                    return current_state, next_state, next_start
            return current_state, None, None
    return current_state, None, None


async def format_schedule_text(name: str, queue_code: str, lang: str, now: datetime) -> str:
    t = TEXTS[lang]
    slots = await get_schedule_for_queue(queue_code, now)
    state, next_type, next_dt = evaluate_power_now(slots, now)

    status_line = t["status_on"] if state == "on" else (t["status_maybe"] if state == "maybe" else (t["status_off"] if state == "off" else "—"))
    if next_type == "off" and next_dt:
        next_line = t["next_off"].format(t=next_dt.strftime("%H:%M"))
    elif next_type == "on" and next_dt:
        next_line = t["next_on"].format(t=next_dt.strftime("%H:%M"))
    else:
        next_line = t["no_more_events"]

    lines = [t["schedule_header"].format(name=name, queue=queue_code, status=status_line, next_info=next_line)]
    for start, end, slot_state in slots:
        end_str = "24:00" if end.date() > start.date() and end.hour == 0 and end.minute == 0 else end.strftime("%H:%M")
        tpl = t["slot_on"] if slot_state == "on" else (t["slot_maybe"] if slot_state == "maybe" else t["slot_off"])
        lines.append(tpl.format(start=start.strftime("%H:%M"), end=end_str))

    return "\n".join(lines)


@router.message(CommandStart())
async def cmd_start(message: Message) -> None:
    await message.answer(TEXTS["uk"]["choose_lang"], reply_markup=lang_kb())


@router.message(Command("app"))
async def cmd_app(message: Message) -> None:
    lang = await get_lang(message.from_user.id)
    t = TEXTS[lang]
    await message.answer(t["open_app_msg"], parse_mode="HTML", reply_markup=mini_app_inline_kb(lang))


@router.message(Command("grid"))
@router.message(F.text.in_({TEXTS["uk"]["btn_grid"], TEXTS["ru"]["btn_grid"], TEXTS["en"]["btn_grid"]}))
async def cmd_grid(message: Message) -> None:
    lang = await get_lang(message.from_user.id)
    t = TEXTS[lang]

    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT id, name, queue_code FROM places WHERE user_id = ? ORDER BY id",
            (message.from_user.id,),
        )
        rows = await cur.fetchall()

    if not rows:
        await message.answer(t["no_places"], reply_markup=main_kb(lang))
        return

    place_id, name, queue_code = rows[0]
    slots = await get_schedule_for_queue(queue_code, now_kyiv())
    text = format_grid_text(name, queue_code, lang, slots, "today")
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Сьогодні", callback_data=f"grid:{place_id}:today"),
                InlineKeyboardButton(text="Завтра", callback_data=f"grid:{place_id}:tomorrow"),
            ],
            [InlineKeyboardButton(text=t["btn_app"], web_app=WebAppInfo(url=WEB_APP_URL))],
        ]
    )
    await message.answer(text, parse_mode="HTML", reply_markup=kb)


@router.callback_query(F.data.startswith("grid:"))
async def cb_grid(callback: CallbackQuery) -> None:
    _, place_id_str, day_key = callback.data.split(":", 2)
    place_id = int(place_id_str)
    lang = await get_lang(callback.from_user.id)
    t = TEXTS[lang]

    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT name, queue_code FROM places WHERE id = ? AND user_id = ?",
            (place_id, callback.from_user.id),
        )
        row = await cur.fetchone()
    if not row:
        await callback.answer()
        return

    name, queue_code = row
    target_dt = now_kyiv() + (timedelta(days=1) if day_key == "tomorrow" else timedelta(0))
    slots = await get_schedule_for_queue(queue_code, target_dt)
    text = format_grid_text(name, queue_code, lang, slots, day_key)
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="Сьогодні", callback_data=f"grid:{place_id}:today"),
                InlineKeyboardButton(text="Завтра", callback_data=f"grid:{place_id}:tomorrow"),
            ],
            [InlineKeyboardButton(text=t["btn_app"], web_app=WebAppInfo(url=WEB_APP_URL))],
        ]
    )
    await callback.message.edit_text(text, parse_mode="HTML", reply_markup=kb)
    await callback.answer()


@router.callback_query(F.data.startswith("lang:"))
async def cb_lang(callback: CallbackQuery) -> None:
    lang = callback.data.split(":", 1)[1]
    if lang not in TEXTS:
        lang = "uk"
    await set_lang(callback.from_user.id, lang)
    t = TEXTS[lang]
    await callback.message.edit_text(t["lang_saved"])
    await callback.message.answer(t["main_menu"], parse_mode="HTML", reply_markup=main_kb(lang))
    await callback.answer()


@router.message(F.text.in_({TEXTS["uk"]["btn_lang"], TEXTS["ru"]["btn_lang"], TEXTS["en"]["btn_lang"]}))
async def btn_lang(message: Message) -> None:
    await message.answer(TEXTS["uk"]["choose_lang"], reply_markup=lang_kb())


@router.message(F.text.in_({TEXTS["uk"]["btn_add_place"], TEXTS["ru"]["btn_add_place"], TEXTS["en"]["btn_add_place"]}))
async def btn_add_place(message: Message, state: FSMContext) -> None:
    lang = await get_lang(message.from_user.id)
    await state.set_state(AddPlaceState.name)
    await message.answer(TEXTS[lang]["ask_name"], parse_mode="HTML")


@router.message(AddPlaceState.name)
async def step_name(message: Message, state: FSMContext) -> None:
    lang = await get_lang(message.from_user.id)
    name = (message.text or "").strip()[:30]
    await state.update_data(name=name)
    await state.set_state(AddPlaceState.queue)
    await message.answer(TEXTS[lang]["ask_queue"], parse_mode="HTML")


@router.message(AddPlaceState.queue)
async def step_queue(message: Message, state: FSMContext) -> None:
    lang = await get_lang(message.from_user.id)
    t = TEXTS[lang]
    queue_code = (message.text or "").strip()
    if not queue_code or len(queue_code) > 15:
        await message.answer(t["bad_queue"], parse_mode="HTML")
        return

    data = await state.get_data()
    now = now_kyiv()
    slots = await get_schedule_for_queue(queue_code, now)
    state_now, _, _ = evaluate_power_now(slots, now)
    init_state = state_now if state_now in {"on", "off"} else None

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT INTO places (user_id, name, queue_code, last_state) VALUES (?, ?, ?, ?)",
            (message.from_user.id, data["name"], queue_code, init_state),
        )
        await db.commit()

    await state.clear()
    await message.answer(
        t["place_saved"].format(name=data["name"], queue=queue_code),
        parse_mode="HTML",
        reply_markup=main_kb(lang),
    )


@router.message(F.text.in_({TEXTS["uk"]["btn_places"], TEXTS["ru"]["btn_places"], TEXTS["en"]["btn_places"]}))
async def btn_places(message: Message) -> None:
    lang = await get_lang(message.from_user.id)
    t = TEXTS[lang]

    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT id, name, queue_code FROM places WHERE user_id = ? ORDER BY id",
            (message.from_user.id,),
        )
        rows = await cur.fetchall()

    if not rows:
        await message.answer(t["no_places"], reply_markup=main_kb(lang))
        return

    lines = [t["places_title"]]
    kb = []
    for place_id, name, queue_code in rows:
        lines.append(t["place_item"].format(name=name, queue=queue_code))
        kb.append([InlineKeyboardButton(text=t["del_place"].format(name=name), callback_data=f"del:{place_id}")])

    await message.answer("\n".join(lines), parse_mode="HTML", reply_markup=InlineKeyboardMarkup(inline_keyboard=kb))


@router.callback_query(F.data.startswith("del:"))
async def cb_del_place(callback: CallbackQuery) -> None:
    place_id = int(callback.data.split(":", 1)[1])
    lang = await get_lang(callback.from_user.id)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM places WHERE id = ? AND user_id = ?", (place_id, callback.from_user.id))
        await db.commit()
    await callback.message.edit_text(TEXTS[lang]["place_deleted"])
    await callback.answer()


@router.message(F.text.in_({TEXTS["uk"]["btn_schedule"], TEXTS["ru"]["btn_schedule"], TEXTS["en"]["btn_schedule"]}))
async def btn_schedule_now(message: Message) -> None:
    lang = await get_lang(message.from_user.id)
    t = TEXTS[lang]

    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT id, name, queue_code FROM places WHERE user_id = ? ORDER BY id",
            (message.from_user.id,),
        )
        rows = await cur.fetchall()

    if not rows:
        await message.answer(t["no_places"], reply_markup=main_kb(lang))
        return

    if len(rows) == 1:
        _, name, queue_code = rows[0]
        text = await format_schedule_text(name, queue_code, lang, now_kyiv())
        await message.answer(text, parse_mode="HTML")
        return

    buttons = [
        [InlineKeyboardButton(text=f"📍 {name} ({queue_code})", callback_data=f"sched:{place_id}")]
        for place_id, name, queue_code in rows
    ]
    await message.answer(t["pick_place_schedule"], reply_markup=InlineKeyboardMarkup(inline_keyboard=buttons))


@router.callback_query(F.data.startswith("sched:"))
async def cb_sched_place(callback: CallbackQuery) -> None:
    place_id = int(callback.data.split(":", 1)[1])
    lang = await get_lang(callback.from_user.id)

    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT name, queue_code FROM places WHERE id = ? AND user_id = ?",
            (place_id, callback.from_user.id),
        )
        row = await cur.fetchone()

    if not row:
        await callback.answer()
        return

    name, queue_code = row
    text = await format_schedule_text(name, queue_code, lang, now_kyiv())
    await callback.message.edit_text(text, parse_mode="HTML")
    await callback.answer()


@router.message(F.text.in_({TEXTS["uk"]["btn_donate"], TEXTS["ru"]["btn_donate"], TEXTS["en"]["btn_donate"]}))
async def btn_donate(message: Message) -> None:
    lang = await get_lang(message.from_user.id)
    await message.answer(TEXTS[lang]["donate_choose"], reply_markup=donate_kb())


@router.callback_query(F.data.startswith("donate:"))
async def cb_donate(callback: CallbackQuery) -> None:
    amount = int(callback.data.split(":", 1)[1])
    lang = await get_lang(callback.from_user.id)
    t = TEXTS[lang]
    await callback.message.answer_invoice(
        title=t["donate_title"],
        description=t["donate_desc"],
        payload=f"stars_{amount}",
        provider_token="",
        currency="XTR",
        prices=[LabeledPrice(label="Stars", amount=amount)],
    )
    await callback.answer()


@router.pre_checkout_query()
async def pre_checkout(query: PreCheckoutQuery) -> None:
    await query.answer(ok=True)


@router.message(F.successful_payment)
async def on_paid(message: Message) -> None:
    lang = await get_lang(message.from_user.id)
    await message.answer(TEXTS[lang]["donate_thanks"], reply_markup=main_kb(lang))


async def power_watcher(bot: Bot) -> None:
    """Перевіряє щохвилини і шле повідомлення в момент включення або вимкнення."""
    while True:
        try:
            now = now_kyiv()
            async with aiosqlite.connect(DB_PATH) as db:
                cur = await db.execute(
                    """
                    SELECT p.id, p.user_id, p.name, p.queue_code, p.last_state, u.lang
                    FROM places p
                    LEFT JOIN users u ON p.user_id = u.user_id
                    """
                )
                places = await cur.fetchall()
                slots_cache: dict[str, list[tuple[datetime, datetime, str]]] = {}

                for place_id, user_id, name, queue_code, last_state, lang in places:
                    lang = lang or "uk"
                    t = TEXTS[lang]

                    if queue_code not in slots_cache:
                        slots_cache[queue_code] = await get_schedule_for_queue(queue_code, now)

                    state_now, _, _ = evaluate_power_now(slots_cache[queue_code], now)
                    if state_now not in {"on", "off"}:
                        continue

                    if last_state is None:
                        await db.execute("UPDATE places SET last_state = ? WHERE id = ?", (state_now, place_id))
                        await db.commit()
                        continue

                    if state_now != last_state:
                        msg = (
                            t["event_on"].format(name=name, queue=queue_code, t=now.strftime("%H:%M"))
                            if state_now == "on"
                            else t["event_off"].format(name=name, queue=queue_code, t=now.strftime("%H:%M"))
                        )
                        await bot.send_message(user_id, msg, parse_mode="HTML")
                        await db.execute("UPDATE places SET last_state = ? WHERE id = ?", (state_now, place_id))
                        await db.commit()
        except Exception as exc:
            logging.exception("Watcher error: %s", exc)

        await asyncio.sleep(60)


CORS_HEADERS = {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "GET, OPTIONS",
    "Access-Control-Allow-Headers": "*",
}


async def handle_health(request: web.Request) -> web.Response:
    return web.Response(text="OK", status=200, headers=CORS_HEADERS)


async def handle_api_schedule(request: web.Request) -> web.Response:
    region = request.query.get("region", "kyiv-region")
    queue = request.query.get("queue", "2.2")
    day = request.query.get("day", "today")

    now = now_kyiv()
    target_dt = now + (timedelta(days=1) if day == "tomorrow" else timedelta(0))
    raw_slots = await get_schedule_for_queue(queue, target_dt, region=region)
    slots = [
        {
            "from": s.strftime("%H:%M"),
            "to": "24:00" if e.date() > s.date() and e.hour == 0 and e.minute == 0 else e.strftime("%H:%M"),
            "on": st == "on",
            "state": st,
        }
        for s, e, st in raw_slots
    ]

    return web.json_response(
        {
            "app": "SVITLO.ALERT",
            "web_app_url": WEB_APP_URL,
            "region": region,
            "queue": queue,
            "day": day,
            "updated_at": now.strftime("%H:%M"),
            "slots": slots,
            "grid": slots_to_hour_grid(raw_slots),
        },
        headers=CORS_HEADERS,
    )


async def handle_options(request: web.Request) -> web.Response:
    return web.Response(status=204, headers=CORS_HEADERS)


async def start_web_server() -> web.AppRunner:
    app = web.Application()
    app.router.add_get("/health", handle_health)
    app.router.add_get("/api/schedule", handle_api_schedule)
    app.router.add_route("OPTIONS", "/{tail:.*}", handle_options)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", PORT)
    await site.start()
    logging.info("HTTP сервер запущено на порту %s", PORT)
    return runner


async def main() -> None:
    if not BOT_TOKEN or "ВСТАВ_СЮДИ" in BOT_TOKEN:
        raise RuntimeError("Встав свій токен від @BotFather у BOT_TOKEN!")

    await init_db()
    bot = Bot(token=BOT_TOKEN)
    dp = Dispatcher()
    dp.include_router(router)

    try:
        await bot.set_chat_menu_button(
            menu_button=MenuButtonWebApp(text="📱 Mini App", web_app=WebAppInfo(url=WEB_APP_URL))
        )
    except Exception as exc:
        logging.warning("Не вдалося оновити Menu Button: %s", exc)

    web_runner = await start_web_server()
    watcher = asyncio.create_task(power_watcher(bot))

    try:
        logging.info("SVITLO.ALERT запущений.")
        await dp.start_polling(bot)
    finally:
        watcher.cancel()
        await web_runner.cleanup()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
