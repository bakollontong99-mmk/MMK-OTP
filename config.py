import os
import re
from dotenv import load_dotenv

load_dotenv()


def _parse_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _parse_int(name: str, default: int, min_val: int | None = None, max_val: int | None = None) -> int:
    raw = os.getenv(name)
    try:
        val = int(raw.strip()) if raw and raw.strip() else default
    except ValueError:
        val = default
    if min_val is not None:
        val = max(min_val, val)
    if max_val is not None:
        val = min(max_val, val)
    return val


def _parse_list(*env_names: str) -> list[str]:
    items: list[str] = []
    seen: set[str] = set()
    for name in env_names:
        raw = os.getenv(name, "")
        for part in re.split(r"[,\n;]+", raw):
            cleaned = part.strip()
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                items.append(cleaned)
    return items


def _parse_int_set(*env_names: str) -> set[int]:
    result: set[int] = set()
    for item in _parse_list(*env_names):
        try:
            result.add(int(item))
        except ValueError:
            pass
    return result


def _parse_style(name: str, default: str) -> str:
    raw = os.getenv(name, default).strip().lower()
    return raw if raw in ("primary", "success", "danger") else ""


def _parse_schedule_times(raw: str) -> list[tuple[int, int]]:
    """Parse daftar jam HH:MM (contoh: '06:00,12:00,18:00,23:59')."""
    parsed: list[tuple[int, int]] = []
    seen: set[tuple[int, int]] = set()
    for part in re.split(r"[,\n;]+", raw or ""):
        token = part.strip()
        m = re.fullmatch(r"(\d{1,2}):(\d{2})", token)
        if not m:
            continue
        hh, mm = int(m.group(1)), int(m.group(2))
        if 0 <= hh <= 23 and 0 <= mm <= 59 and (hh, mm) not in seen:
            seen.add((hh, mm))
            parsed.append((hh, mm))
    parsed.sort()
    return parsed


BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()

# Mendukung 1 atau banyak Chat ID (multi grup/channel), dipisah koma
CHAT_IDS = _parse_list("TELEGRAM_CHAT_ID", "TELEGRAM_CHAT_IDS")
CHAT_ID = CHAT_IDS[0] if CHAT_IDS else ""

FORWARD_CHAT_ID = os.getenv("FORWARD_CHAT_ID", "").strip()

# Owner ID untuk akses /live (bisa lebih dari 1, dipisah koma)
OWNER_IDS = _parse_int_set("OWNER_ID", "OWNER_IDS")

# =====================================================================
# Panel 1: AugesTel IPRN API (limit: 5 req/min per key)
# =====================================================================
AUGESTEL_URL = os.getenv(
    "AUGESTEL_URL", "https://augestel.com/api/v1/iprn/messages"
).strip()
AUGESTEL_API_KEYS = _parse_list("AUGESTEL_API_KEY", "AUGESTEL_API_KEYS")
_raw_aug_type = os.getenv("AUGESTEL_TYPE", "all").strip().lower()
AUGESTEL_TYPE = _raw_aug_type if _raw_aug_type in ("all", "a2p", "p2p") else "all"
AUGESTEL_ONLY_DELIVERED = _parse_bool("AUGESTEL_ONLY_DELIVERED", True)
# Minimal 13 detik per key agar tidak melanggar 5 req/menit (request 429 tetap dihitung!)
AUGESTEL_POLL_INTERVAL = _parse_int("AUGESTEL_POLL_INTERVAL", 15, min_val=13, max_val=300)
AUGESTEL_PER_PAGE = _parse_int("AUGESTEL_PER_PAGE", 50, min_val=1, max_val=200)

# =====================================================================
# Panel 2: BARQ SMS Agent API (limit: 40 req/min per key)
# =====================================================================
BARQSMS_URL = os.getenv(
    "BARQSMS_URL", "https://api.barqsms.org/agent-api/v1/sms"
).strip()
BARQSMS_API_KEYS = _parse_list("BARQSMS_API_KEY", "BARQSMS_API_KEYS")
BARQSMS_POLL_INTERVAL = _parse_int("BARQSMS_POLL_INTERVAL", 10, min_val=3, max_val=300)
BARQSMS_LIMIT = _parse_int("BARQSMS_LIMIT", 100, min_val=1, max_val=500)

# Gabungan sumber panel aktif: list of (panel_type, endpoint_url, api_keys)
PANEL_SOURCES: list[tuple[str, str, list[str]]] = []
if AUGESTEL_API_KEYS:
    PANEL_SOURCES.append(("augestel", AUGESTEL_URL, AUGESTEL_API_KEYS))
if BARQSMS_API_KEYS:
    PANEL_SOURCES.append(("barqsms", BARQSMS_URL, BARQSMS_API_KEYS))

DB_PATH = os.getenv("DB_PATH", "/data/seen.sqlite3").strip()

# Zona waktu harian (default WIB = UTC+7)
TIMEZONE_OFFSET_HOURS = _parse_int("TIMEZONE_OFFSET_HOURS", 7, min_val=-12, max_val=14)

# Jadwal auto-kirim Live Traffic + Soft Refresh 4x dalam 24 jam (tiap 6 jam)
AUTO_LIVE_ENABLED = _parse_bool("AUTO_LIVE_ENABLED", True)
AUTO_LIVE_TIMES = _parse_schedule_times(
    os.getenv("AUTO_LIVE_TIMES", "06:00,12:00,18:00,23:59")
) or [(6, 0), (12, 0), (18, 0), (23, 59)]
AUTO_LIVE_SKIP_EMPTY = _parse_bool("AUTO_LIVE_SKIP_EMPTY", False)

# Sensor nomor: 2266-𝐌𝐌𝐊𝟵𝟵-7918
MASK_NUMBER = _parse_bool("MASK_NUMBER", True)
MASK_TEXT = os.getenv("MASK_TEXT", "-𝐌𝐌𝐊𝟵𝟵-").strip() or "-𝐌𝐌𝐊𝟵𝟵-"

COPY_OTP_WITH_DASH = _parse_bool("COPY_OTP_WITH_DASH", False)
SKIP_INITIAL_BACKLOG = _parse_bool("SKIP_INITIAL_BACKLOG", True)

# Warna tombol: kiri biru (primary), kanan hijau (success)
OTP_BUTTON_STYLE = _parse_style(
    "OTP_BUTTON_STYLE", os.getenv("BUTTON_STYLE", "primary")
)
GET_NUMBER_TEXT = os.getenv("GET_NUMBER_TEXT", "GET NUMBER").strip() or "GET NUMBER"
GET_NUMBER_URL = os.getenv("GET_NUMBER_URL", "https://t.me/MMK99_FILE").strip()
GET_NUMBER_STYLE = _parse_style("GET_NUMBER_STYLE", "success")
