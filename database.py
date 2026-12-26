import hashlib
import logging
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from config import (
    DB_PATH,
    FORWARD_CHAT_ID,
    GET_NUMBER_STYLE,
    GET_NUMBER_TEXT,
    GET_NUMBER_URL,
    OTP_BUTTON_STYLE,
    TIMEZONE_OFFSET_HOURS,
)

log = logging.getLogger("sms-db")


def get_local_tz() -> timezone:
    return timezone(timedelta(hours=TIMEZONE_OFFSET_HOURS))


def current_day_key() -> str:
    return datetime.now(get_local_tz()).strftime("%Y-%m-%d")


def record_day_key(received_at: str | None) -> str:
    """Konversi timestamp received_at dari panel (UTC ISO) ke tanggal lokal (WIB)."""
    raw = str(received_at or "").strip()
    if raw:
        try:
            normalized = raw.replace("Z", "+00:00")
            dt = datetime.fromisoformat(normalized)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(get_local_tz()).strftime("%Y-%m-%d")
        except ValueError:
            pass
    return current_day_key()


def _resolve_db_path(configured_path: str) -> str:
    target = configured_path or "./data/seen.sqlite3"
    parent = os.path.dirname(os.path.abspath(target))
    try:
        if parent:
            os.makedirs(parent, exist_ok=True)
        test_conn = sqlite3.connect(target)
        test_conn.close()
        return target
    except Exception as exc:
        fallback = os.path.abspath("./data/seen.sqlite3")
        os.makedirs(os.path.dirname(fallback), exist_ok=True)
        log.warning(
            "Tidak bisa membuka DB di %s (%s). Beralih ke %s.",
            target,
            exc,
            fallback,
        )
        return fallback


class SeenStore:
    def __init__(self):
        resolved_path = _resolve_db_path(DB_PATH)
        self.db_path = resolved_path
        self.conn = sqlite3.connect(resolved_path, check_same_thread=False)
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS seen (
                fingerprint TEXT PRIMARY KEY,
                seen_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS traffic_log (
                fingerprint TEXT PRIMARY KEY,
                day_key TEXT NOT NULL,
                country_code TEXT NOT NULL,
                country_name TEXT NOT NULL,
                flag TEXT NOT NULL,
                dial_code TEXT NOT NULL,
                prefix_label TEXT NOT NULL,
                service_name TEXT NOT NULL,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS bot_state (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
            """
        )
        self.conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_traffic_day ON traffic_log(day_key)"
        )
        self.conn.commit()
        self.prune_old_traffic(keep_days=7)
        log.info("SQLite siap di %s", resolved_path)

    @staticmethod
    def fingerprint(record: dict) -> str:
        barq_id = record.get("_barq_id")
        if barq_id is not None:
            raw = f"barqsms|{barq_id}"
            return hashlib.sha256(raw.encode("utf-8")).hexdigest()

        parts = [
            str(record.get("_panel", "")),
            str(record.get("received_at", "")),
            str(record.get("sender_id", "")),
            str(record.get("range_name", "")),
            str(record.get("number", "")),
            str(record.get("sms", "")),
        ]
        raw = "|".join(parts)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def is_empty(self) -> bool:
        row = self.conn.execute("SELECT 1 FROM seen LIMIT 1").fetchone()
        return row is None

    def seen(self, fingerprint: str) -> bool:
        row = self.conn.execute(
            "SELECT 1 FROM seen WHERE fingerprint = ?", (fingerprint,)
        ).fetchone()
        return row is not None

    def mark_seen(self, fingerprint: str):
        self.conn.execute(
            "INSERT OR IGNORE INTO seen(fingerprint) VALUES (?)", (fingerprint,)
        )
        self.conn.commit()

    def get_state(self, key: str) -> str | None:
        row = self.conn.execute(
            "SELECT value FROM bot_state WHERE key = ?", (key,)
        ).fetchone()
        return str(row[0]) if row else None

    def set_state(self, key: str, value: str):
        self.conn.execute(
            "INSERT OR REPLACE INTO bot_state(key, value) VALUES (?, ?)",
            (key, value),
        )
        self.conn.commit()

    def record_traffic(self, fingerprint: str, meta: dict, received_at: str | None = None):
        day_key = record_day_key(received_at)
        self.conn.execute(
            """
            INSERT OR IGNORE INTO traffic_log(
                fingerprint, day_key, country_code, country_name,
                flag, dial_code, prefix_label, service_name
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                fingerprint,
                day_key,
                str(meta.get("country_code", "XX")),
                str(meta.get("country_name", "Unknown")),
                str(meta.get("flag", "🌐")),
                str(meta.get("dial_code", "")),
                str(meta.get("prefix_label", "Unknown")),
                str(meta.get("service_name", "Unknown")),
            ),
        )
        self.conn.commit()

    def prune_old_traffic(self, keep_days: int = 7):
        cutoff = (datetime.now(get_local_tz()) - timedelta(days=keep_days)).strftime(
            "%Y-%m-%d"
        )
        self.conn.execute("DELETE FROM traffic_log WHERE day_key < ?", (cutoff,))
        self.conn.commit()

    def maintenance(self):
        """Pemeliharaan ringan database saat soft refresh berkala."""
        self.prune_old_traffic(keep_days=7)
        try:
            self.conn.execute("PRAGMA optimize")
            self.conn.commit()
        except Exception as exc:
            log.warning("PRAGMA optimize dilewati: %s", exc)

    def get_live_stats(self, day_key: str | None = None) -> dict:
        target_day = day_key or current_day_key()
        rows = self.conn.execute(
            """
            SELECT country_code, country_name, flag, dial_code, prefix_label, COUNT(*) AS cnt
            FROM traffic_log
            WHERE day_key = ?
            GROUP BY country_code, country_name, flag, dial_code, prefix_label
            """,
            (target_day,),
        ).fetchall()

        countries_map: dict[tuple[str, str], dict] = {}
        total_sms = 0

        for cc, cname, flag, dial, prefix_label, cnt in rows:
            total_sms += cnt
            key = (cc, dial)
            entry = countries_map.get(key)
            if entry is None:
                entry = {
                    "country_code": cc,
                    "country_name": cname,
                    "flag": flag,
                    "dial_code": dial,
                    "total": 0,
                    "prefixes": [],
                }
                countries_map[key] = entry
            entry["total"] += cnt
            entry["prefixes"].append((prefix_label, cnt))

        countries = list(countries_map.values())
        for entry in countries:
            entry["prefixes"].sort(key=lambda item: (-item[1], item[0]))
        countries.sort(key=lambda entry: (-entry["total"], entry["country_code"]))

        return {
            "day_key": target_day,
            "total_sms": total_sms,
            "total_countries": len(countries),
            "countries": countries,
        }

    @staticmethod
    def build_reply_markup_dict(
        otp_display: str | None,
        otp_copy: str | None,
        sms_body: str = "",
        use_style: bool = True,
    ) -> dict | None:
        """
        Baris 1: [ 381-088 (biru / primary) ] [ GET NUMBER (hijau / success) ]
        """
        rows: list[list[dict]] = []
        row1: list[dict] = []

        if otp_display and otp_copy:
            otp_btn: dict = {
                "text": otp_display,
                "copy_text": {"text": otp_copy[:256]},
            }
            if use_style and OTP_BUTTON_STYLE:
                otp_btn["style"] = OTP_BUTTON_STYLE
            row1.append(otp_btn)
        elif sms_body:
            sms_btn: dict = {
                "text": "COPY SMS",
                "copy_text": {"text": sms_body[:256]},
            }
            if use_style and OTP_BUTTON_STYLE:
                sms_btn["style"] = OTP_BUTTON_STYLE
            row1.append(sms_btn)

        if GET_NUMBER_URL:
            get_btn: dict = {
                "text": GET_NUMBER_TEXT,
                "url": GET_NUMBER_URL,
            }
            if use_style and GET_NUMBER_STYLE:
                get_btn["style"] = GET_NUMBER_STYLE
            row1.append(get_btn)

        if row1:
            rows.append(row1)

        if FORWARD_CHAT_ID and otp_copy:
            fwd_btn: dict = {
                "text": "➡️ Teruskan",
                "callback_data": f"fwd:{otp_copy}"[:64],
            }
            if use_style and OTP_BUTTON_STYLE:
                fwd_btn["style"] = OTP_BUTTON_STYLE
            rows.append([fwd_btn])

        if not rows:
            return None
        return {"inline_keyboard": rows}

    def close(self):
        self.conn.close()
