import asyncio
import logging
import os
from datetime import datetime, timedelta, timezone
import aiohttp
from aiohttp import web
import aiosqlite
from aiogram import Bot, Dispatcher, F, types
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (
    ReplyKeyboardMarkup, KeyboardButton,
    InlineKeyboardButton, LabeledPrice, PreCheckoutQuery
)
from aiogram.utils.keyboard import InlineKeyboardBuilder

# ==========================================
# НАЛАШТУВАННЯ (ПІДТРИМКА ENV ДЛЯ RENDER)
# ==========================================
BOT_TOKEN = os.getenv("BOT_TOKEN") or "9212989849:AAHZg8bZA8QI0FXaJYGq9CUjfk3w36CgpR0"
ADMIN_ID = int(os.getenv("ADMIN_ID", "0"))
DB_PATH = os.getenv("DB_PATH", "outages_bot.db")

# HTTP-сервер для UptimeRobot та Render health-check
HTTP_HOST = "0.0.0.0"
HTTP_PORT = int(os.getenv("PORT", "10000"))
HEALTH_SECRET = os.getenv("HEALTH_SECRET", "")  # опціонально для /db-backup

CURRENCY = "XTR"
MIN_STARS = 1
MAX_STARS = 5000
MAX_LOCATIONS_PER_USER = 10

NOTIFY_LEAD_OPTIONS = [0, 5, 10, 15, 30, 45, 60]

REGIONS = {
    "kyiv": {
        "title": "м. Київ",
        "slug": "kyiv-city",
        "districts": {
            "all": ("Усе місто (загальний графік)", None),
            "holosiivskyi": ("Голосіївський р-н", None),
            "darnytskyi": ("Дарницький р-н", None),
            "desnianskyi": ("Деснянський р-н", None),
            "dniprovskyi": ("Дніпровський р-н", None),
            "obolon": ("Оболонський р-н", None),
            "pecherskyi": ("Печерський р-н", None),
            "podilskyi": ("Подільський р-н", None),
            "sviatoshynskyi": ("Святошинський р-н", None),
            "solomianskyi": ("Солом'янський р-н", None),
            "shevchenkivskyi": ("Шевченківський р-н", None),
        },
    },
    "kyiv_obl": {
        "title": "Київська область",
        "slug": "kyiv-region",
        "districts": {
            "all": ("Уся область (загальний графік)", None),
            "fastivskyi": ("Фастівський р-н", None),
            "buchanskyi": ("Бучанський р-н", None),
            "brovarskyi": ("Броварський р-н", None),
            "boryspilskyi": ("Бориспільський р-н", None),
            "bilotserkivskyi": ("Білоцерківський р-н", None),
            "vyshhorodskyi": ("Вишгородський р-н", None),
            "obukhivskyi": ("Обухівський р-н", None),
        },
    },
    "vinnytsia": {
        "title": "Вінницька область",
        "slug": "vinnytsia-region",
        "districts": {
            "all": ("Уся область", None),
            "vinnytskyi": ("Вінницький р-н", None),
            "haisynskyi": ("Гайсинський р-н", None),
            "zhmerynskyi": ("Жмеринський р-н", None),
            "mohyliv_podilskyi": ("Могилів-Подільський р-н", None),
            "tulchynskyi": ("Тульчинський р-н", None),
            "khmilnytskyi_v": ("Хмільницький р-н", None),
        },
    },
    "volyn": {
        "title": "Волинська область",
        "slug": "volyn-region",
        "districts": {
            "all": ("Уся область", None),
            "lutskyi": ("Луцький р-н", None),
            "kovelskyi": ("Ковельський р-н", None),
            "volodymyrskyi": ("Володимирський р-н", None),
            "kamin_kashyrskyi": ("Камінь-Каширський р-н", None),
        },
    },
    "dnipro": {
        "title": "Дніпропетровська область",
        "slug": "dnipro-region",
        "districts": {
            "all": ("Уся область", None),
            "dniprovskyi_d": ("Дніпровський р-н", None),
            "kryvorizkyi": ("Криворізький р-н", None),
            "kamianskyi": ("Кам'янський р-н", None),
            "nikopolskyi": ("Нікопольський р-н", None),
            "novomoskovskyi": ("Самарівський (Новомосковський) р-н", None),
            "pavlohradskyi": ("Павлоградський р-н", None),
            "synelnykivskyi": ("Синельниківський р-н", None),
        },
    },
    "donetsk": {
        "title": "Донецька область",
        "slug": "donetsk-region",
        "districts": {
            "all": ("Уся область", None),
            "kramatorskyi": ("Краматорський р-н", None),
            "pokrovskyi": ("Покровський р-н", None),
            "bakhmutskyi": ("Бахмутський р-н", None),
            "volnovaskyi": ("Волноваський р-н", None),
        },
    },
    "zhytomyr": {
        "title": "Житомирська область",
        "slug": "zhytomyr-region",
        "districts": {
            "all": ("Уся область", None),
            "zhytomyrskyi": ("Житомирський р-н", None),
            "berdychivskyi": ("Бердичівський р-н", None),
            "korostenskyi": ("Коростенський р-н", None),
            "zviahelskyi": ("Звягельський р-н", None),
        },
    },
    "zakarpattia": {
        "title": "Закарпатська область",
        "slug": "zakarpattia-region",
        "districts": {
            "all": ("Уся область", None),
            "uzhhorodskyi": ("Ужгородський р-н", None),
            "mukachivskyi": ("Мукачівський р-н", None),
            "berehivskyi": ("Берегівський р-н", None),
            "khustskyi": ("Хустський р-н", None),
            "tiachivskyi": ("Тячівський р-н", None),
            "rakhivskyi": ("Рахівський р-н", None),
        },
    },
    "zaporizhzhia": {
        "title": "Запорізька область",
        "slug": "zaporizhzhia-region",
        "districts": {
            "all": ("Уся область", None),
            "zaporizkyi": ("Запорізький р-н", None),
            "berdianskyi": ("Бердянський р-н", None),
            "vasylivskyi": ("Василівський р-н", None),
            "melitopolskyi": ("Мелітопольський р-н", None),
            "polohivskyi": ("Пологівський р-н", None),
        },
    },
    "ivano_frankivsk": {
        "title": "Івано-Франківська обл.",
        "slug": "ivano-frankivsk-region",
        "districts": {
            "all": ("Уся область", None),
            "ivano_frankivskyi": ("Івано-Франківський р-н", None),
            "kaluskyi": ("Калуський р-н", None),
            "kolomyiskyi": ("Коломийський р-н", None),
            "kosivskyi": ("Косівський р-н", None),
            "nadvirnianskyi": ("Надвірнянський р-н", None),
            "verkhovynskyi": ("Верховинський р-н", None),
        },
    },
    "kirovohrad": {
        "title": "Кіровоградська область",
        "slug": "kirovohrad-region",
        "districts": {
            "all": ("Уся область", None),
            "kropyvnytskyi": ("Кропивницький р-н", None),
            "oleksandriiskyi": ("Олександрійський р-н", None),
            "holovanivskyi": ("Голованівський р-н", None),
            "novoukrainskyi": ("Новоукраїнський р-н", None),
        },
    },
    "lviv": {
        "title": "Львівська область",
        "slug": "lviv-region",
        "districts": {
            "all": ("Уся область", None),
            "lvivskyi": ("Львівський р-н", None),
            "drohobytskyi": ("Дрогобицький р-н", None),
            "stryiskyi": ("Стрийський р-н", None),
            "chervonohradskyi": ("Шептицький (Червоноградський) р-н", None),
            "sambirskyi": ("Самбірський р-н", None),
            "yavorivskyi": ("Яворівський р-н", None),
            "zolochivskyi": ("Золочівський р-н", None),
        },
    },
    "mykolaiv": {
        "title": "Миколаївська область",
        "slug": "mykolaiv-region",
        "districts": {
            "all": ("Уся область", None),
            "mykolaivskyi": ("Миколаївський р-н", None),
            "voznesenskyi": ("Вознесенський р-н", None),
            "pervomaiskyi": ("Первомайський р-н", None),
            "bashtanskyi": ("Баштанський р-н", None),
        },
    },
    "odesa": {
        "title": "Одеська область",
        "slug": "odesa-region",
        "districts": {
            "all": ("Уся область", None),
            "odeskyi": ("Одеський р-н", None),
            "bilhorod_dnistrovskyi": ("Білгород-Дністровський р-н", None),
            "bolhradskyi": ("Болградський р-н", None),
            "izmailskyi": ("Ізмаїльський р-н", None),
            "podilskyi_o": ("Подільський р-н", None),
            "rozdilnianskyi": ("Роздільнянський р-н", None),
            "berezivskyi": ("Березівський р-н", None),
        },
    },
    "poltava": {
        "title": "Полтавська область",
        "slug": "poltava-region",
        "districts": {
            "all": ("Уся область", None),
            "poltavskyi": ("Полтавський р-н", None),
            "kremenchutskyi": ("Кременчуцький р-н", None),
            "lubenskyi": ("Лубенський р-н", None),
            "myrhorodskyi": ("Миргородський р-н", None),
        },
    },
    "rivne": {
        "title": "Рівненська область",
        "slug": "rivne-region",
        "districts": {
            "all": ("Уся область", None),
            "rivnenskyi": ("Рівненський р-н", None),
            "dubenskyi": ("Дубенський р-н", None),
            "sarnenskyi": ("Сарненський р-н", None),
            "varaskyi": ("Вараський р-н", None),
        },
    },
    "sumy": {
        "title": "Сумська область",
        "slug": "sumy-region",
        "districts": {
            "all": ("Уся область", None),
            "sumskyi": ("Сумський р-н", None),
            "konotopskyi": ("Конотопський р-н", None),
            "okhtyrskyi": ("Охтирський р-н", None),
            "shostkynskyi": ("Шосткинський р-н", None),
            "romenskyi": ("Роменський р-н", None),
        },
    },
    "ternopil": {
        "title": "Тернопільська область",
        "slug": "ternopil-region",
        "districts": {
            "all": ("Уся область", None),
            "ternopilskyi": ("Тернопільський р-н", None),
            "chortkivskyi": ("Чортківський р-н", None),
            "kremenetskyi": ("Кременецький р-н", None),
        },
    },
    "kharkiv": {
        "title": "Харківська область",
        "slug": "kharkiv-region",
        "districts": {
            "all": ("Уся область", None),
            "kharkivskyi": ("Харківський р-н", None),
            "iziumskyi": ("Ізюмський р-н", None),
            "krasnohradskyi": ("Берестинський (Красноградський) р-н", None),
            "kupyanskyi": ("Куп'янський р-н", None),
            "lozivskyi": ("Лозівський р-н", None),
            "chuhuivskyi": ("Чугуївський р-н", None),
            "bohodukhivskyi": ("Богодухівський р-н", None),
        },
    },
    "kherson": {
        "title": "Херсонська область",
        "slug": "kherson-region",
        "districts": {
            "all": ("Уся область", None),
            "khersonskyi": ("Херсонський р-н", None),
            "beryslavskyi": ("Бериславський р-н", None),
            "kakhovskyi": ("Каховський р-н", None),
            "henicheskyi": ("Генічеський р-н", None),
            "skadovskyi": ("Скадовський р-н", None),
        },
    },
    "khmelnytskyi": {
        "title": "Хмельницька область",
        "slug": "khmelnytskyi-region",
        "districts": {
            "all": ("Уся область", None),
            "khmelnytskyi_r": ("Хмельницький р-н", None),
            "kamianets_podilskyi": ("Кам'янець-Подільський р-н", None),
            "shepetivskyi": ("Шепетівський р-н", None),
        },
    },
    "cherkasy": {
        "title": "Черкаська область",
        "slug": "cherkasy-region",
        "districts": {
            "all": ("Уся область", None),
            "cherkaskyi": ("Черкаський р-н", None),
            "umanskyi": ("Уманський р-н", None),
            "zvenyhorodskyi": ("Звенигородський р-н", None),
            "zolotoniskyi": ("Золотоніський р-н", None),
        },
    },
    "chernivtsi": {
        "title": "Чернівецька область",
        "slug": "chernivtsi-region",
        "districts": {
            "all": ("Уся область", None),
            "chernivetskyi": ("Чернівецький р-н", None),
            "vyzhnytskyi": ("Вижницький р-н", None),
            "dnistrovskyi": ("Дністровський р-н", None),
        },
    },
    "chernihiv": {
        "title": "Чернігівська область",
        "slug": "chernihiv-region",
        "districts": {
            "all": ("Уся область", None),
            "chernihivskyi": ("Чернігівський р-н", None),
            "nizhynskyi": ("Ніжинський р-н", None),
            "prylutskyi": ("Прилуцький р-н", None),
            "novhorod_siverskyi": ("Новгород-Сіверський р-н", None),
            "koriukivskyi": ("Корюківський р-н", None),
        },
    },
}

QUEUES = [
    "1.1", "1.2",
    "2.1", "2.2",
    "3.1", "3.2",
    "4.1", "4.2",
    "5.1", "5.2",
    "6.1", "6.2",
]

KYIV_TZ = timezone(timedelta(hours=2))
START_TIME = datetime.now(KYIV_TZ)

logging.basicConfig(level=logging.INFO)
bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()


class BotStates(StatesGroup):
    waiting_for_stars = State()
    waiting_for_loc_name = State()
    waiting_for_rename_loc = State()


# ==========================================
# ДОПОМІЖНІ ФУНКЦІЇ РЕГІОНІВ
# ==========================================
def get_region_title(region_key: str) -> str:
    reg = REGIONS.get(region_key)
    return reg["title"] if reg else region_key


def get_district_title(region_key: str, district_key: str) -> str:
    reg = REGIONS.get(region_key)
    if not reg:
        return district_key
    dist = reg["districts"].get(district_key)
    return dist[0] if dist else "Уся область"


def get_source_slug(region_key: str, district_key: str) -> str:
    reg = REGIONS.get(region_key, REGIONS["kyiv_obl"])
    dist = reg["districts"].get(district_key)
    if dist and dist[1]:
        return dist[1]
    return reg["slug"]


def format_loc_full(loc: dict) -> str:
    r_title = get_region_title(loc["region"])
    d_title = get_district_title(loc["region"], loc["district"])
    place = r_title if loc["district"] == "all" else f"{r_title} • {d_title}"
    return f"<b>{loc['name']}</b> ({place})"


# ==========================================
# БАЗА ДАНИХ SQLITE
# ==========================================
async def init_db():
    db_dir = os.path.dirname(os.path.abspath(DB_PATH))
    if db_dir and not os.path.exists(db_dir):
        os.makedirs(db_dir, exist_ok=True)

    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                active_loc_id INTEGER,
                notify_minutes INTEGER DEFAULT 15
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS locations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                region TEXT DEFAULT 'kyiv_obl',
                district TEXT DEFAULT 'all',
                queue TEXT DEFAULT '1.1'
            )
        """)
        await db.execute("""
            CREATE TABLE IF NOT EXISTS sent_alerts (
                alert_key TEXT PRIMARY KEY,
                created_at TEXT
            )
        """)

        cursor = await db.execute("PRAGMA table_info(users)")
        u_cols = [row[1] for row in await cursor.fetchall()]
        if "active_loc_id" not in u_cols:
            await db.execute("ALTER TABLE users ADD COLUMN active_loc_id INTEGER")
        if "notify_minutes" not in u_cols:
            await db.execute("ALTER TABLE users ADD COLUMN notify_minutes INTEGER DEFAULT 15")

        await db.commit()


async def ensure_user_and_active_loc(user_id: int) -> tuple[dict, dict, list[dict]]:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "SELECT active_loc_id, notify_minutes FROM users WHERE user_id = ?",
            (user_id,)
        )
        u_row = await cur.fetchone()
        if not u_row:
            await db.execute(
                "INSERT INTO users (user_id, active_loc_id, notify_minutes) VALUES (?, NULL, 15)",
                (user_id,)
            )
            await db.commit()
            active_loc_id = None
            notify_minutes = 15
        else:
            active_loc_id = u_row[0]
            notify_minutes = u_row[1] if u_row[1] is not None else 15

        cur = await db.execute(
            "SELECT id, name, region, district, queue FROM locations WHERE user_id = ? ORDER BY id ASC",
            (user_id,)
        )
        loc_rows = await cur.fetchall()

        if not loc_rows:
            cur_ins = await db.execute(
                "INSERT INTO locations (user_id, name, region, district, queue) VALUES (?, '🏠 Дім', 'kyiv_obl', 'all', '1.1')",
                (user_id,)
            )
            new_id = cur_ins.lastrowid
            await db.execute("UPDATE users SET active_loc_id = ? WHERE user_id = ?", (new_id, user_id))
            await db.commit()
            loc_rows = [(new_id, "🏠 Дім", "kyiv_obl", "all", "1.1")]
            active_loc_id = new_id

        locations = []
        for r in loc_rows:
            reg_k = r[2] if r[2] in REGIONS else "kyiv_obl"
            dist_k = r[3] if r[3] in REGIONS[reg_k]["districts"] else "all"
            locations.append({
                "id": r[0],
                "name": r[1],
                "region": reg_k,
                "district": dist_k,
                "queue": r[4],
            })

        active_loc = next((l for l in locations if l["id"] == active_loc_id), locations[0])
        if active_loc["id"] != active_loc_id:
            await db.execute("UPDATE users SET active_loc_id = ? WHERE user_id = ?", (active_loc["id"], user_id))
            await db.commit()

        user_info = {
            "user_id": user_id,
            "active_loc_id": active_loc["id"],
            "notify_minutes": notify_minutes,
        }
        return user_info, active_loc, locations


async def set_active_location(user_id: int, loc_id: int):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET active_loc_id = ? WHERE user_id = ?", (loc_id, user_id))
        await db.commit()


async def set_notify_minutes(user_id: int, minutes: int):
    await ensure_user_and_active_loc(user_id)
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("UPDATE users SET notify_minutes = ? WHERE user_id = ?", (minutes, user_id))
        await db.commit()


async def update_location(loc_id: int, name: str = None, region: str = None, district: str = None, queue: str = None):
    async with aiosqlite.connect(DB_PATH) as db:
        if name is not None:
            await db.execute("UPDATE locations SET name = ? WHERE id = ?", (name, loc_id))
        if region is not None:
            await db.execute("UPDATE locations SET region = ? WHERE id = ?", (region, loc_id))
        if district is not None:
            await db.execute("UPDATE locations SET district = ? WHERE id = ?", (district, loc_id))
        if queue is not None:
            await db.execute("UPDATE locations SET queue = ? WHERE id = ?", (queue, loc_id))
        await db.commit()


async def create_location(user_id: int, name: str, region: str = "kyiv_obl", district: str = "all", queue: str = "1.1") -> int:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute(
            "INSERT INTO locations (user_id, name, region, district, queue) VALUES (?, ?, ?, ?, ?)",
            (user_id, name, region, district, queue)
        )
        new_id = cur.lastrowid
        await db.execute("UPDATE users SET active_loc_id = ? WHERE user_id = ?", (new_id, user_id))
        await db.commit()
        return new_id


async def delete_location(user_id: int, loc_id: int) -> bool:
    _, _, locs = await ensure_user_and_active_loc(user_id)
    if len(locs) <= 1:
        return False
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute("DELETE FROM locations WHERE id = ? AND user_id = ?", (loc_id, user_id))
        await db.commit()
    await ensure_user_and_active_loc(user_id)
    return True


# ==========================================
# ПАРСИНГ РЕАЛЬНИХ JSON ГРАФІКІВ (З КЕШЕМ І RETRY)
# ==========================================
_JSON_CACHE: dict[str, tuple[datetime, dict]] = {}


async def _get_region_json(slug: str) -> dict | None:
    now = datetime.now(KYIV_TZ)
    cached = _JSON_CACHE.get(slug)
    if cached and (now - cached[0]).total_seconds() < 180:
        return cached[1]

    url = f"https://raw.githubusercontent.com/uapowerguardkit/outage-data-ua/main/data/{slug}.json"
    for attempt in range(2):
        try:
            timeout = aiohttp.ClientTimeout(total=8)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get(url) as resp:
                    if resp.status == 200:
                        data = await resp.json(content_type=None)
                        if isinstance(data, dict):
                            _JSON_CACHE[slug] = (now, data)
                            return data
        except Exception as e:
            logging.warning(f"Спроба {attempt + 1} завантаження {url} не вдалася: {e}")
            if attempt == 0:
                await asyncio.sleep(0.5)

    return cached[1] if cached else None


def _status_pair_from_code(code: str) -> tuple[str, str]:
    c = str(code).strip().lower()
    if c in ("no", "off", "0"):
        return ("❌ Відключення", "❌ Відключення")
    if c in ("first", "1st"):
        return ("❌ Відключення", "✅ Світло є")
    if c in ("second", "2nd"):
        return ("✅ Світло є", "❌ Відключення")
    if c in ("maybe", "possible", "grey"):
        return ("⚠️ Можливе відключення", "⚠️ Можливе відключення")
    if c == "mfirst":
        return ("⚠️ Можливе відключення", "✅ Світло є")
    if c == "msecond":
        return ("✅ Світло є", "⚠️ Можливе відключення")
    return ("✅ Світло є", "✅ Світло є")


def _extract_half_hours(hours_dict: dict) -> list[tuple[str, str, str]]:
    half_slots = []
    for h in range(24):
        raw_val = hours_dict.get(str(h + 1), hours_dict.get(str(h), "yes"))
        st_first, st_second = _status_pair_from_code(raw_val)

        s1 = f"{h:02d}:00"
        m1 = f"{h:02d}:30"
        e1 = f"{(h + 1) % 24:02d}:00"

        half_slots.append((s1, m1, st_first))
        half_slots.append((m1, e1, st_second))
    return half_slots


def _compress_half_hours(half_slots: list[tuple[str, str, str]]) -> list[tuple[str, str]]:
    if not half_slots:
        return []
    result = []
    cur_start, cur_end, cur_status = half_slots[0]

    for s, e, st in half_slots[1:]:
        if st == cur_status and cur_end != "00:00":
            cur_end = e
        else:
            result.append((f"{cur_start} - {cur_end}", cur_status))
            cur_start, cur_end, cur_status = s, e, st

    result.append((f"{cur_start} - {cur_end}", cur_status))
    return result


def _pick_queue_hours(container: dict, queue: str, district_key: str) -> dict | None:
    if not isinstance(container, dict):
        return None
    gpv_key = f"GPV{queue}"

    if district_key != "all":
        for d_k, d_v in container.items():
            if isinstance(d_v, dict) and district_key.split("_")[0] in str(d_k).lower():
                q_hours = d_v.get(gpv_key) or d_v.get(queue)
                if isinstance(q_hours, dict) and q_hours:
                    return q_hours

    q_data = container.get(gpv_key) or container.get(queue)
    if isinstance(q_data, dict) and q_data:
        return q_data
    return None


def _find_day_in_fact(fact_data: dict, target_dt: datetime, queue: str, district_key: str) -> dict | None:
    if not isinstance(fact_data, dict):
        return None

    target_date_str = target_dt.strftime("%Y-%m-%d")

    for key, day_payload in fact_data.items():
        if not isinstance(day_payload, dict):
            continue

        matched = False
        if str(key) == target_date_str:
            matched = True
        elif str(key).isdigit():
            dt_from_ts = datetime.fromtimestamp(int(key), tz=KYIV_TZ)
            if dt_from_ts.strftime("%Y-%m-%d") == target_date_str:
                matched = True

        if matched:
            q_data = _pick_queue_hours(day_payload, queue, district_key)
            if q_data:
                return q_data
    return None


def _find_day_in_preset(preset_data: dict, target_dt: datetime, queue: str, district_key: str) -> dict | None:
    if not isinstance(preset_data, dict):
        return None

    q_week = _pick_queue_hours(preset_data, queue, district_key)
    if not isinstance(q_week, dict):
        return None

    weekday_str = str(target_dt.isoweekday())
    day_hours = q_week.get(weekday_str)
    if isinstance(day_hours, dict) and day_hours:
        return day_hours
    return None


async def fetch_schedule(region_key: str, district_key: str, queue: str) -> dict:
    now = datetime.now(KYIV_TZ)
    tomorrow = now + timedelta(days=1)

    slug = get_source_slug(region_key, district_key)
    remote_json = await _get_region_json(slug)

    if not isinstance(remote_json, dict):
        return {"ok": False, "error": "Не вдалося отримати дані від сервера джерела. Спробуй через хвилину."}

    fact_data = remote_json.get("fact", {}).get("data", {}) if isinstance(remote_json.get("fact"), dict) else {}
    preset_data = remote_json.get("preset", {}).get("data", {}) if isinstance(remote_json.get("preset"), dict) else {}

    today_raw = _find_day_in_fact(fact_data, now, queue, district_key)
    today_type = "Оперативний графік (fact)"
    if not today_raw:
        today_raw = _find_day_in_preset(preset_data, now, queue, district_key)
        today_type = "Плановий тижневий графік (preset)"

    tomorrow_raw = _find_day_in_fact(fact_data, tomorrow, queue, district_key)
    tomorrow_type = "Оперативний графік (fact)"
    if not tomorrow_raw:
        tomorrow_raw = _find_day_in_preset(preset_data, tomorrow, queue, district_key)
        tomorrow_type = "Плановий тижневий графік (preset)"

    if not today_raw:
        return {
            "ok": False,
            "error": (
                f"Для обраного регіону та черги <b>{queue}</b> у джерелі зараз немає активних таблиць відключень "
                f"(можливо, діють екстрені/аварійні відключення або графіки не застосовуються)."
            ),
        }

    today_half = _extract_half_hours(today_raw)
    today_compressed = _compress_half_hours(today_half)

    cur_idx = now.hour * 2 + (1 if now.minute >= 30 else 0)
    status_now = today_half[cur_idx][2]

    next_event = "До кінця доби змін за графіком немає"
    for idx in range(cur_idx + 1, 48):
        if today_half[idx][2] != status_now:
            next_event = f"{today_half[idx][2]} о <b>{today_half[idx][0]}</b>"
            break

    tomorrow_half = _extract_half_hours(tomorrow_raw) if tomorrow_raw else None
    tomorrow_compressed = _compress_half_hours(tomorrow_half) if tomorrow_half else None

    return {
        "ok": True,
        "status_now": status_now,
        "next_event": next_event,
        "today": today_compressed,
        "today_half": today_half,
        "today_type": today_type,
        "tomorrow": tomorrow_compressed,
        "tomorrow_half": tomorrow_half,
        "tomorrow_type": tomorrow_type,
    }


# ==========================================
# ФОНОВИЙ ПЛАНУВАЛЬНИК СПОВІЩЕНЬ
# ==========================================
async def _was_alert_sent(alert_key: str) -> bool:
    async with aiosqlite.connect(DB_PATH) as db:
        cur = await db.execute("SELECT 1 FROM sent_alerts WHERE alert_key = ?", (alert_key,))
        return (await cur.fetchone()) is not None


async def _mark_alert_sent(alert_key: str):
    async with aiosqlite.connect(DB_PATH) as db:
        await db.execute(
            "INSERT OR IGNORE INTO sent_alerts (alert_key, created_at) VALUES (?, ?)",
            (alert_key, datetime.now(KYIV_TZ).isoformat())
        )
        await db.commit()


def _extract_transitions(today_half: list, tomorrow_half: list | None, base_day: datetime) -> list[tuple[datetime, str, str]]:
    day_start = base_day.replace(hour=0, minute=0, second=0, microsecond=0)
    combined = [(day_start + timedelta(minutes=30 * i), st) for i, (_, _, st) in enumerate(today_half)]
    if tomorrow_half:
        next_day_start = day_start + timedelta(days=1)
        combined.extend(
            (next_day_start + timedelta(minutes=30 * i), st)
            for i, (_, _, st) in enumerate(tomorrow_half[:6])
        )

    transitions = []
    for i in range(1, len(combined)):
        dt_i, st_i = combined[i]
        _, st_prev = combined[i - 1]
        if st_i != st_prev:
            transitions.append((dt_i, st_prev, st_i))
    return transitions


async def notifications_worker():
    while True:
        try:
            now = datetime.now(KYIV_TZ)
            async with aiosqlite.connect(DB_PATH) as db:
                cur = await db.execute(
                    "SELECT user_id, active_loc_id, notify_minutes FROM users WHERE notify_minutes > 0"
                )
                users = await cur.fetchall()

            for user_id, active_loc_id, lead_min in users:
                _, active_loc, _ = await ensure_user_and_active_loc(user_id)
                sched = await fetch_schedule(active_loc["region"], active_loc["district"], active_loc["queue"])
                if not sched["ok"]:
                    continue

                transitions = _extract_transitions(sched["today_half"], sched["tomorrow_half"], now)
                loc_header = f"{format_loc_full(active_loc)} • Черга <b>{active_loc['queue']}</b>"

                for event_dt, old_st, new_st in transitions:
                    diff_sec = (event_dt - now).total_seconds()
                    event_time_str = event_dt.strftime("%H:%M")
                    event_id = event_dt.strftime("%Y%m%d_%H%M")

                    lead_sec = lead_min * 60
                    if lead_sec - 30 <= diff_sec <= lead_sec + 30:
                        key_pre = f"pre:{user_id}:{active_loc['id']}:{event_id}:{lead_min}"
                        if not await _was_alert_sent(key_pre):
                            await _mark_alert_sent(key_pre)
                            if "✅" in new_st:
                                title = f"⏳ <b>Через {lead_min} хв (о {event_time_str}) мають УВІМКНУТИ світло!</b>"
                            elif "❌" in new_st:
                                title = f"⚠️ <b>Через {lead_min} хв (о {event_time_str}) планове ВИМКНЕННЯ світла!</b>"
                            else:
                                title = f"🔔 <b>Через {lead_min} хв (о {event_time_str}) зміна статусу: {new_st}</b>"

                            try:
                                await bot.send_message(user_id, f"{title}\n📍 {loc_header}", parse_mode="HTML")
                            except Exception:
                                pass

                    if -30 <= diff_sec <= 30:
                        key_exact = f"exact:{user_id}:{active_loc['id']}:{event_id}"
                        if not await _was_alert_sent(key_exact):
                            await _mark_alert_sent(key_exact)
                            if "✅" in new_st:
                                title = f"💡 <b>{event_time_str} — за графіком світло вже мало з'явитися!</b>"
                            elif "❌" in new_st:
                                title = f"🌑 <b>{event_time_str} — початок планового відключення за графіком.</b>"
                            else:
                                title = f"🕒 <b>{event_time_str} — статус за графіком: {new_st}</b>"

                            try:
                                await bot.send_message(user_id, f"{title}\n📍 {loc_header}", parse_mode="HTML")
                            except Exception:
                                pass

        except Exception as e:
            logging.error(f"Помилка у notifications_worker: {e}")

        await asyncio.sleep(30)


# ==========================================
# HTTP-СЕРВЕР ДЛЯ RENDER + UPTIMEROBOT
# ==========================================
async def _handle_health(request: web.Request) -> web.Response:
    uptime_sec = int((datetime.now(KYIV_TZ) - START_TIME).total_seconds())
    return web.json_response({
        "status": "ok",
        "service": "ua-outages-bot",
        "uptime_seconds": uptime_sec,
        "timestamp": datetime.now(KYIV_TZ).isoformat(),
    })


async def _handle_db_backup(request: web.Request) -> web.Response:
    if not HEALTH_SECRET or request.query.get("secret") != HEALTH_SECRET:
        return web.Response(status=403, text="Forbidden")
    if not os.path.exists(DB_PATH):
        return web.Response(status=404, text="Database not found")
    return web.FileResponse(DB_PATH, filename=os.path.basename(DB_PATH))


async def start_http_server() -> web.AppRunner:
    app = web.Application()
    app.router.add_get("/", _handle_health)
    app.router.add_get("/health", _handle_health)
    app.router.add_get("/db-backup", _handle_db_backup)

    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    site = web.TCPSite(runner, HTTP_HOST, HTTP_PORT)
    await site.start()
    logging.info(f"HTTP health-сервер запущено на {HTTP_HOST}:{HTTP_PORT}")
    return runner


# ==========================================
# КЛАВІАТУРИ
# ==========================================
def main_menu() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="⚡ Графік на сьогодні"), KeyboardButton(text="💡 Чи є зараз світло?")],
            [KeyboardButton(text="📅 Графік на завтра"), KeyboardButton(text="📌 Мої локації")],
            [KeyboardButton(text="⚙️ Налаштування"), KeyboardButton(text="⭐️ Задонатити зірками")],
        ],
        resize_keyboard=True
    )


def settings_keyboard(user_info: dict, active_loc: dict):
    builder = InlineKeyboardBuilder()
    r_title = get_region_title(active_loc["region"])
    d_title = get_district_title(active_loc["region"], active_loc["district"])
    lead = user_info["notify_minutes"]
    notif_text = f"🔔 За {lead} хв + вчасно" if lead > 0 else "🔕 Вимкнено"

    builder.row(InlineKeyboardButton(text=f"📌 Активна локація: {active_loc['name']}", callback_data="menu_locations"))
    builder.row(InlineKeyboardButton(text="✏️ Перейменувати локацію", callback_data="rename_loc"))
    builder.row(InlineKeyboardButton(text=f"📍 Область: {r_title}", callback_data="menu_region:0"))
    builder.row(InlineKeyboardButton(text=f"🏘 Район: {d_title}", callback_data="menu_district:0"))
    builder.row(InlineKeyboardButton(text=f"🔢 Черга: {active_loc['queue']}", callback_data="menu_queue"))
    builder.row(InlineKeyboardButton(text=f"Сповіщення: {notif_text}", callback_data="menu_notify"))
    return builder.as_markup()


def locations_keyboard(locations: list[dict], active_id: int):
    builder = InlineKeyboardBuilder()
    for loc in locations:
        mark = "✅ " if loc["id"] == active_id else ""
        r_short = get_region_title(loc["region"])
        builder.row(
            InlineKeyboardButton(
                text=f"{mark}{loc['name']} ({r_short}, {loc['queue']})",
                callback_data=f"switch_loc:{loc['id']}"
            )
        )

    if len(locations) < MAX_LOCATIONS_PER_USER:
        builder.row(InlineKeyboardButton(text="➕ Додати нову локацію", callback_data="add_loc_start"))

    if len(locations) > 1:
        builder.row(InlineKeyboardButton(text="🗑 Видалити поточну локацію", callback_data=f"del_loc:{active_id}"))

    builder.row(InlineKeyboardButton(text="⚙️ Налаштувати поточну", callback_data="back_settings"))
    return builder.as_markup()


def notify_keyboard(current_minutes: int):
    builder = InlineKeyboardBuilder()
    for m in NOTIFY_LEAD_OPTIONS:
        mark = "✅ " if m == current_minutes else ""
        label = f"{mark}🔕 Вимкнути" if m == 0 else f"{mark}За {m} хв"
        builder.add(InlineKeyboardButton(text=label, callback_data=f"set_notif:{m}"))
    builder.adjust(2)
    builder.row(InlineKeyboardButton(text="🔙 До налаштувань", callback_data="back_settings"))
    return builder.as_markup()


def regions_keyboard(page: int = 0):
    items = list(REGIONS.items())
    per_page = 8
    total_pages = (len(items) + per_page - 1) // per_page
    page = max(0, min(page, total_pages - 1))

    chunk = items[page * per_page : (page + 1) * per_page]
    builder = InlineKeyboardBuilder()

    for code, data in chunk:
        builder.add(InlineKeyboardButton(text=data["title"], callback_data=f"set_reg:{code}"))
    builder.adjust(2)

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(text="⬅️ Назад", callback_data=f"menu_region:{page - 1}"))
    nav.append(InlineKeyboardButton(text=f"{page + 1}/{total_pages}", callback_data="noop"))
    if page < total_pages - 1:
        nav.append(InlineKeyboardButton(text="Вперед ➡️", callback_data=f"menu_region:{page + 1}"))
    builder.row(*nav)

    builder.row(InlineKeyboardButton(text="🔙 До налаштувань", callback_data="back_settings"))
    return builder.as_markup()


def districts_keyboard(region_key: str, page: int = 0):
    reg = REGIONS.get(region_key, REGIONS["kyiv_obl"])
    items = list(reg["districts"].items())
    per_page = 6
    total_pages = (len(items) + per_page - 1) // per_page
    page = max(0, min(page, total_pages - 1))

    chunk = items[page * per_page : (page + 1) * per_page]
    builder = InlineKeyboardBuilder()

    for d_code, (d_title, _) in chunk:
        builder.row(InlineKeyboardButton(text=d_title, callback_data=f"set_dist:{region_key}:{d_code}"))

    if total_pages > 1:
        nav = []
        if page > 0:
            nav.append(InlineKeyboardButton(text="⬅️ Назад", callback_data=f"menu_district:{page - 1}"))
        nav.append(InlineKeyboardButton(text=f"{page + 1}/{total_pages}", callback_data="noop"))
        if page < total_pages - 1:
            nav.append(InlineKeyboardButton(text="Вперед ➡️", callback_data=f"menu_district:{page + 1}"))
        builder.row(*nav)

    builder.row(InlineKeyboardButton(text="🔙 До налаштувань", callback_data="back_settings"))
    return builder.as_markup()


def cancel_keyboard(callback_data: str = "cancel_state"):
    builder = InlineKeyboardBuilder()
    builder.row(InlineKeyboardButton(text="❌ Скасувати", callback_data=callback_data))
    return builder.as_markup()


# ==========================================
# ОСНОВНІ КОМАНДИ ТА МЕНЮ
# ==========================================
@dp.message(CommandStart())
async def cmd_start(message: types.Message, state: FSMContext):
    await state.clear()
    user_info, active_loc, _ = await ensure_user_and_active_loc(message.from_user.id)
    lead = user_info["notify_minutes"]
    notif_line = f"🔔 Сповіщення: за <b>{lead} хв</b> + у момент зміни" if lead > 0 else "🔕 Сповіщення: вимкнено"

    await message.answer(
        f"👋 <b>Привіт, {message.from_user.first_name}!</b>\n\n"
        f"📌 Активна локація: {format_loc_full(active_loc)}\n"
        f"🔢 Черга: <b>{active_loc['queue']}</b>\n"
        f"{notif_line}\n\n"
        f"Обирай дію в меню нижче:",
        parse_mode="HTML",
        reply_markup=main_menu()
    )


@dp.message(F.text == "⚡ Графік на сьогодні")
async def on_today(message: types.Message, state: FSMContext):
    await state.clear()
    _, active_loc, _ = await ensure_user_and_active_loc(message.from_user.id)
    loc_label = format_loc_full(active_loc)
    data = await fetch_schedule(active_loc["region"], active_loc["district"], active_loc["queue"])

    if not data["ok"]:
        await message.answer(f"📌 {loc_label}\n\n⚠️ {data['error']}", parse_mode="HTML")
        return

    rows = "\n".join(f"<code>{slot}</code> — {status}" for slot, status in data["today"])
    date_str = datetime.now(KYIV_TZ).strftime("%d.%m.%Y")

    await message.answer(
        f"⚡ <b>Графік на {date_str}</b>\n"
        f"📌 {loc_label} | Черга <b>{active_loc['queue']}</b>\n"
        f"───────────────\n"
        f"{rows}\n"
        f"───────────────\n"
        f"ℹ️ {data['today_type']}",
        parse_mode="HTML"
    )


@dp.message(F.text == "💡 Чи є зараз світло?")
async def on_now(message: types.Message, state: FSMContext):
    await state.clear()
    _, active_loc, _ = await ensure_user_and_active_loc(message.from_user.id)
    loc_label = format_loc_full(active_loc)
    data = await fetch_schedule(active_loc["region"], active_loc["district"], active_loc["queue"])

    if not data["ok"]:
        await message.answer(f"📌 {loc_label}\n\n⚠️ {data['error']}", parse_mode="HTML")
        return

    await message.answer(
        f"📌 {loc_label} | Черга <b>{active_loc['queue']}</b>\n\n"
        f"За графіком зараз: <b>{data['status_now']}</b>\n"
        f"Наступна зміна: {data['next_event']}\n\n"
        f"<i>Примітка: під час екстрених/аварійних відключень фактичний час може відрізнятися від графіка.</i>",
        parse_mode="HTML"
    )


@dp.message(F.text == "📅 Графік на завтра")
async def on_tomorrow(message: types.Message, state: FSMContext):
    await state.clear()
    _, active_loc, _ = await ensure_user_and_active_loc(message.from_user.id)
    loc_label = format_loc_full(active_loc)
    data = await fetch_schedule(active_loc["region"], active_loc["district"], active_loc["queue"])
    tomorrow_str = (datetime.now(KYIV_TZ) + timedelta(days=1)).strftime("%d.%m.%Y")

    if not data["ok"] or not data["tomorrow"]:
        await message.answer(
            f"📅 <b>Графік на {tomorrow_str}</b>\n"
            f"📌 {loc_label} | Черга <b>{active_loc['queue']}</b>\n\n"
            f"ℹ️ Графік на завтра ще не опубліковано.",
            parse_mode="HTML"
        )
        return

    rows = "\n".join(f"<code>{slot}</code> — {status}" for slot, status in data["tomorrow"])
    await message.answer(
        f"📅 <b>Графік на {tomorrow_str}</b>\n"
        f"📌 {loc_label} | Черга <b>{active_loc['queue']}</b>\n"
        f"───────────────\n"
        f"{rows}\n"
        f"───────────────\n"
        f"ℹ️ {data['tomorrow_type']}",
        parse_mode="HTML"
    )


# ==========================================
# МУЛЬТИЛОКАЦІЇ
# ==========================================
@dp.message(F.text == "📌 Мої локації")
async def on_locations_menu(message: types.Message, state: FSMContext):
    await state.clear()
    user_info, active_loc, locs = await ensure_user_and_active_loc(message.from_user.id)
    await message.answer(
        f"📌 <b>Твої локації</b>\n"
        f"Зараз обрана: {format_loc_full(active_loc)} • Черга <b>{active_loc['queue']}</b>\n\n"
        f"Натисни на локацію, щоб перемкнутися, або додай нову:",
        parse_mode="HTML",
        reply_markup=locations_keyboard(locs, user_info["active_loc_id"])
    )


@dp.callback_query(F.data == "menu_locations")
async def cb_menu_locations(callback: types.CallbackQuery):
    user_info, active_loc, locs = await ensure_user_and_active_loc(callback.from_user.id)
    await callback.message.edit_text(
        f"📌 <b>Твої локації</b>\n"
        f"Зараз обрана: {format_loc_full(active_loc)} • Черга <b>{active_loc['queue']}</b>\n\n"
        f"Натисни на локацію, щоб перемкнутися, або додай нову:",
        parse_mode="HTML",
        reply_markup=locations_keyboard(locs, user_info["active_loc_id"])
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("switch_loc:"))
async def cb_switch_location(callback: types.CallbackQuery):
    loc_id = int(callback.data.split(":", 1)[1])
    await set_active_location(callback.from_user.id, loc_id)
    _, active_loc, _ = await ensure_user_and_active_loc(callback.from_user.id)
    await callback.answer(f"✅ Обрано: {active_loc['name']}")
    await cb_menu_locations(callback)


@dp.callback_query(F.data == "add_loc_start")
async def cb_add_loc_start(callback: types.CallbackQuery, state: FSMContext):
    _, _, locs = await ensure_user_and_active_loc(callback.from_user.id)
    if len(locs) >= MAX_LOCATIONS_PER_USER:
        await callback.answer(f"Максимум {MAX_LOCATIONS_PER_USER} локацій", show_alert=True)
        return

    await state.set_state(BotStates.waiting_for_loc_name)
    builder = InlineKeyboardBuilder()
    for preset in ("🏠 Дім", "💼 Робота", "🏡 Дача", "🏫 Школа"):
        builder.add(InlineKeyboardButton(text=preset, callback_data=f"preset_loc:{preset}"))
    builder.adjust(2)
    builder.row(InlineKeyboardButton(text="❌ Скасувати", callback_data="cancel_state"))

    await callback.message.edit_text(
        "➕ <b>Нова локація</b>\n\n"
        "Обери готову назву кнопкою нижче або просто <b>напиши свою назву</b> в чат:",
        parse_mode="HTML",
        reply_markup=builder.as_markup()
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("preset_loc:"))
async def cb_preset_loc_name(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    name = callback.data.split(":", 1)[1]
    _, active_loc, _ = await ensure_user_and_active_loc(callback.from_user.id)
    await create_location(
        callback.from_user.id,
        name=name,
        region=active_loc["region"],
        district=active_loc["district"],
        queue=active_loc["queue"],
    )
    await callback.answer(f"✅ Створено «{name}»")
    await callback.message.edit_text(
        f"📍 <b>Крок 1/2. Обери область для «{name}»:</b>",
        parse_mode="HTML",
        reply_markup=regions_keyboard(0)
    )


@dp.message(BotStates.waiting_for_loc_name)
async def on_custom_loc_name(message: types.Message, state: FSMContext):
    name = (message.text or "").strip()[:30]
    if not name:
        await message.answer("⚠️ Напиши назву текстом (до 30 символів):")
        return

    await state.clear()
    _, active_loc, _ = await ensure_user_and_active_loc(message.from_user.id)
    await create_location(
        message.from_user.id,
        name=name,
        region=active_loc["region"],
        district=active_loc["district"],
        queue=active_loc["queue"],
    )
    await message.answer(
        f"✅ Локацію <b>{name}</b> створено!\n\n"
        f"📍 <b>Крок 1/2. Обери область для «{name}»:</b>",
        parse_mode="HTML",
        reply_markup=regions_keyboard(0)
    )


@dp.callback_query(F.data == "rename_loc")
async def cb_rename_loc(callback: types.CallbackQuery, state: FSMContext):
    _, active_loc, _ = await ensure_user_and_active_loc(callback.from_user.id)
    await state.set_state(BotStates.waiting_for_rename_loc)
    await callback.message.edit_text(
        f"✏️ Введи нову назву для локації <b>{active_loc['name']}</b> (до 30 символів):",
        parse_mode="HTML",
        reply_markup=cancel_keyboard()
    )
    await callback.answer()


@dp.message(BotStates.waiting_for_rename_loc)
async def on_rename_loc_text(message: types.Message, state: FSMContext):
    new_name = (message.text or "").strip()[:30]
    if not new_name:
        await message.answer("⚠️ Напиши назву текстом:")
        return

    await state.clear()
    user_info, active_loc, _ = await ensure_user_and_active_loc(message.from_user.id)
    await update_location(active_loc["id"], name=new_name)
    _, active_loc, _ = await ensure_user_and_active_loc(message.from_user.id)

    await message.answer(
        f"✅ Перейменовано на <b>{new_name}</b>!",
        parse_mode="HTML",
        reply_markup=settings_keyboard(user_info, active_loc)
    )


@dp.callback_query(F.data.startswith("del_loc:"))
async def cb_delete_loc(callback: types.CallbackQuery):
    loc_id = int(callback.data.split(":", 1)[1])
    ok = await delete_location(callback.from_user.id, loc_id)
    if ok:
        await callback.answer("🗑 Локацію видалено")
        await cb_menu_locations(callback)
    else:
        await callback.answer("⚠️ Не можна видалити єдину локацію", show_alert=True)


# ==========================================
# НАЛАШТУВАННЯ
# ==========================================
@dp.message(F.text == "⚙️ Налаштування")
async def on_settings(message: types.Message, state: FSMContext):
    await state.clear()
    user_info, active_loc, _ = await ensure_user_and_active_loc(message.from_user.id)
    await message.answer(
        f"⚙️ <b>Налаштування</b>\n"
        f"Редагується локація: {format_loc_full(active_loc)}",
        parse_mode="HTML",
        reply_markup=settings_keyboard(user_info, active_loc)
    )


@dp.callback_query(F.data == "noop")
async def cb_noop(callback: types.CallbackQuery):
    await callback.answer()


@dp.callback_query(F.data == "cancel_state")
async def cb_cancel_state(callback: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text("❌ Дію скасовано.")
    await callback.answer()


@dp.callback_query(F.data == "back_settings")
async def cb_back_settings(callback: types.CallbackQuery):
    user_info, active_loc, _ = await ensure_user_and_active_loc(callback.from_user.id)
    await callback.message.edit_text(
        f"⚙️ <b>Налаштування</b>\n"
        f"Редагується локація: {format_loc_full(active_loc)}",
        parse_mode="HTML",
        reply_markup=settings_keyboard(user_info, active_loc)
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("menu_region:"))
async def cb_menu_region(callback: types.CallbackQuery):
    page = int(callback.data.split(":", 1)[1])
    _, active_loc, _ = await ensure_user_and_active_loc(callback.from_user.id)
    await callback.message.edit_text(
        f"📍 <b>Крок 1/2. Обери область для «{active_loc['name']}»:</b>",
        parse_mode="HTML",
        reply_markup=regions_keyboard(page)
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("set_reg:"))
async def cb_set_region(callback: types.CallbackQuery):
    reg_code = callback.data.split(":", 1)[1]
    _, active_loc, _ = await ensure_user_and_active_loc(callback.from_user.id)
    if reg_code in REGIONS:
        await update_location(active_loc["id"], region=reg_code, district="all")
        await callback.answer(f"✅ Обрано: {get_region_title(reg_code)}")
        await callback.message.edit_text(
            f"🏘 <b>Крок 2/2. Обери район для «{active_loc['name']}» ({get_region_title(reg_code)}):</b>",
            parse_mode="HTML",
            reply_markup=districts_keyboard(reg_code, page=0)
        )
    else:
        await cb_back_settings(callback)


@dp.callback_query(F.data.startswith("menu_district:"))
async def cb_menu_district(callback: types.CallbackQuery):
    page = int(callback.data.split(":", 1)[1])
    _, active_loc, _ = await ensure_user_and_active_loc(callback.from_user.id)
    reg_code = active_loc["region"]
    await callback.message.edit_text(
        f"🏘 <b>Обери район для «{active_loc['name']}» ({get_region_title(reg_code)}):</b>",
        parse_mode="HTML",
        reply_markup=districts_keyboard(reg_code, page=page)
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("set_dist:"))
async def cb_set_district(callback: types.CallbackQuery):
    _, reg_code, dist_code = callback.data.split(":", 2)
    _, active_loc, _ = await ensure_user_and_active_loc(callback.from_user.id)
    if reg_code in REGIONS and dist_code in REGIONS[reg_code]["districts"]:
        await update_location(active_loc["id"], region=reg_code, district=dist_code)
        await callback.answer(f"✅ Район: {get_district_title(reg_code, dist_code)}")
    await cb_back_settings(callback)


@dp.callback_query(F.data == "menu_queue")
async def cb_menu_queue(callback: types.CallbackQuery):
    _, active_loc, _ = await ensure_user_and_active_loc(callback.from_user.id)
    builder = InlineKeyboardBuilder()
    for q in QUEUES:
        builder.add(InlineKeyboardButton(text=q, callback_data=f"set_q:{q}"))
    builder.adjust(4)
    builder.row(InlineKeyboardButton(text="🔙 Назад", callback_data="back_settings"))

    await callback.message.edit_text(
        f"🔢 <b>Обери чергу для «{active_loc['name']}»:</b>",
        parse_mode="HTML",
        reply_markup=builder.as_markup()
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("set_q:"))
async def cb_set_queue(callback: types.CallbackQuery):
    q = callback.data.split(":", 1)[1]
    _, active_loc, _ = await ensure_user_and_active_loc(callback.from_user.id)
    await update_location(active_loc["id"], queue=q)
    await callback.answer(f"✅ Чергу {q} збережено")
    await cb_back_settings(callback)


@dp.callback_query(F.data == "menu_notify")
async def cb_menu_notify(callback: types.CallbackQuery):
    user_info, _, _ = await ensure_user_and_active_loc(callback.from_user.id)
    await callback.message.edit_text(
        "🔔 <b>Налаштування сповіщень</b>\n\n"
        "Обери, за скільки хвилин до ввімкнення/вимкнення світла надсилати попередження "
        "(плюс бот надішле друге повідомлення рівно в час зміни за графіком):",
        parse_mode="HTML",
        reply_markup=notify_keyboard(user_info["notify_minutes"])
    )
    await callback.answer()


@dp.callback_query(F.data.startswith("set_notif:"))
async def cb_set_notif(callback: types.CallbackQuery):
    minutes = int(callback.data.split(":", 1)[1])
    await set_notify_minutes(callback.from_user.id, minutes)
    msg = "🔕 Сповіщення вимкнено" if minutes == 0 else f"🔔 Попередження за {minutes} хв + у момент зміни"
    await callback.answer(msg)
    await cb_back_settings(callback)


# ==========================================
# ДОНАТИ В ЗІРКАХ (SEND_INVOICE -> XTR)
# ==========================================
@dp.message(F.text == "⭐️ Задонатити зірками")
async def on_donate_start(message: types.Message, state: FSMContext):
    await state.set_state(BotStates.waiting_for_stars)
    await message.answer(
        f"⭐️ <b>Скільки зірок хочеш задонатити?</b>\n"
        f"Введи ціле число від <b>{MIN_STARS}</b> до <b>{MAX_STARS}</b>:",
        parse_mode="HTML",
        reply_markup=cancel_keyboard()
    )


@dp.message(BotStates.waiting_for_stars)
async def on_donate_amount(message: types.Message, state: FSMContext):
    raw = (message.text or "").strip()
    if not raw.isdigit():
        await message.answer("⚠️ Введи просто ціле число, наприклад <code>25</code>.", parse_mode="HTML")
        return

    stars = int(raw)
    if not (MIN_STARS <= stars <= MAX_STARS):
        await message.answer(f"⚠️ Число має бути від {MIN_STARS} до {MAX_STARS}. Спробуй ще раз:")
        return

    await state.clear()

    await bot.send_invoice(
        chat_id=message.chat.id,
        title="Донат зірками",
        description=f"Підтримка бота на {stars} ⭐️",
        payload=f"stars_{message.from_user.id}_{stars}",
        provider_token="",
        currency=CURRENCY,
        prices=[LabeledPrice(label=f"{stars} ⭐️", amount=stars)],
    )


@dp.pre_checkout_query()
async def on_pre_checkout(pre_checkout_query: PreCheckoutQuery):
    await bot.answer_pre_checkout_query(pre_checkout_query.id, ok=True)


@dp.message(F.successful_payment)
async def on_successful_payment(message: types.Message):
    stars = message.successful_payment.total_amount
    await message.answer(
        f"🎉 <b>Дякую за {stars} ⭐️!</b>\n"
        f"Підтримка отримана, круто що ти з нами!",
        parse_mode="HTML"
    )

    if ADMIN_ID:
        who = f"@{message.from_user.username}" if message.from_user.username else str(message.from_user.id)
        try:
            await bot.send_message(ADMIN_ID, f"⭐️ Отримано донат: <b>{stars} зірок</b> від {who}", parse_mode="HTML")
        except Exception:
            pass


# ==========================================
# ЗАПУСК З КОРЕКТНИМ ЗАВЕРШЕННЯМ
# ==========================================
async def main():
    await init_db()
    runner = await start_http_server()
    worker_task = asyncio.create_task(notifications_worker())

    try:
        logging.info("Запуск Telegram polling...")
        await dp.start_polling(bot)
    finally:
        worker_task.cancel()
        await asyncio.gather(worker_task, return_exceptions=True)
        await runner.cleanup()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
