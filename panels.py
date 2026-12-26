import asyncio
import hashlib
import logging
import time
from datetime import datetime, timedelta, timezone
import httpx

from config import (
    AUGESTEL_ONLY_DELIVERED,
    AUGESTEL_PER_PAGE,
    AUGESTEL_POLL_INTERVAL,
    AUGESTEL_TYPE,
    BARQSMS_LIMIT,
    BARQSMS_POLL_INTERVAL,
    PANEL_SOURCES,
)

log = logging.getLogger("sms-panels")


class PanelRateLimitError(Exception):
    def __init__(self, retry_after: int, message: str = "Rate limit exceeded"):
        super().__init__(message)
        self.retry_after = retry_after


class PanelAPIError(Exception):
    def __init__(self, status_code: int, code: str, message: str):
        super().__init__(f"HTTP {status_code} ({code}): {message}")
        self.status_code = status_code
        self.code = code
        self.message = message


def _key_hash(api_key: str) -> str:
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:16]


class MultiPanelClient:
    """
    Client multi-panel dengan timer cooldown independen per API key untuk:
    1. AugesTel IPRN API (GET /api/v1/iprn/messages, Bearer Auth, 5 req/menit)
    2. BARQ SMS Agent API (GET /agent-api/v1/sms, Bearer Auth, 40 req/menit, cursor after/next_after)
    """

    def __init__(self):
        self._client: httpx.AsyncClient | None = None
        # Cooldown independen per (panel_name, key_hash) menggunakan time.monotonic()
        self._next_poll_at: dict[str, float] = {}

    async def open(self):
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(20.0, connect=10.0),
                follow_redirects=True,
            )

    async def close(self):
        if self._client is not None:
            await self._client.aclose()
            self._client = None

    async def soft_refresh(self):
        """Tutup dan buka ulang koneksi HTTP agar pool koneksi selalu segar."""
        await self.close()
        await self.open()
        log.info("Soft refresh koneksi HTTP panel SMS selesai.")

    @staticmethod
    def _extract_error(response: httpx.Response) -> tuple[str, str, int]:
        """Mengembalikan (code, message, retry_after_from_body)."""
        retry_body = 0
        try:
            payload = response.json()
            if isinstance(payload, dict):
                # Format AugesTel: {"success": false, "error": {"code": "...", "message": "...", "retry_after": 45}}
                err = payload.get("error")
                if isinstance(err, dict):
                    try:
                        retry_body = int(float(err.get("retry_after", 0) or 0))
                    except (TypeError, ValueError):
                        retry_body = 0
                    return (
                        str(err.get("code", "unknown_error")),
                        str(err.get("message", response.text[:200])),
                        retry_body,
                    )
                # Format BARQ SMS 429/error: {"error": "rate_limited", "retry_after": 12, "message": "..."}
                if isinstance(err, str):
                    try:
                        retry_body = int(float(payload.get("retry_after", 0) or 0))
                    except (TypeError, ValueError):
                        retry_body = 0
                    msg = payload.get("message") or payload.get("detail") or err
                    return (err, str(msg), retry_body)
                # Format BARQ SMS detail: {"detail": "invalid API key"} atau {"detail": {...}}
                if "detail" in payload:
                    detail = payload["detail"]
                    return ("detail", str(detail), 0)
                if "message" in payload:
                    return (
                        str(payload.get("code", "api_error")),
                        str(payload["message"]),
                        0,
                    )
        except Exception:
            pass
        return ("http_error", response.text[:200] or response.reason_phrase, 0)

    @staticmethod
    def _compute_retry_after(response: httpx.Response, retry_body: int, default_wait: int = 15) -> int:
        candidates = [default_wait]
        if retry_body > 0:
            candidates.append(retry_body)

        retry_hdr = response.headers.get("Retry-After")
        if retry_hdr:
            try:
                candidates.append(int(float(retry_hdr)))
            except ValueError:
                pass

        reset_hdr = response.headers.get("X-RateLimit-Reset")
        if reset_hdr:
            try:
                reset_ts = float(reset_hdr)
                delta = int(reset_ts - time.time()) + 1
                if 1 <= delta <= 600:
                    candidates.append(delta)
            except ValueError:
                pass

        # Tambahkan buffer 2 detik agar tidak terpotong kuota lagi oleh 429
        return max(candidates) + 2

    async def _fetch_augestel(self, url: str, api_key: str) -> tuple[list[dict], int]:
        """
        Fetch GET https://augestel.com/api/v1/iprn/messages
        Mengembalikan (normalized_records, next_wait_seconds).
        """
        if self._client is None:
            await self.open()

        now_utc = datetime.now(timezone.utc)
        start_date = (now_utc - timedelta(days=1)).strftime("%Y-%m-%d")
        end_date = now_utc.strftime("%Y-%m-%d")

        params = {
            "start_date": start_date,
            "end_date": end_date,
            "type": AUGESTEL_TYPE,
            "page": 1,
            "per_page": AUGESTEL_PER_PAGE,
        }
        headers = {
            "Authorization": f"Bearer {api_key}",
            "Accept": "application/json",
        }

        response = await self._client.get(url, params=params, headers=headers)

        if response.status_code == 429:
            _, msg, retry_body = self._extract_error(response)
            wait = self._compute_retry_after(response, retry_body, default_wait=20)
            raise PanelRateLimitError(wait, msg)

        if response.status_code >= 400:
            code, msg, _ = self._extract_error(response)
            raise PanelAPIError(response.status_code, code, msg)

        payload = response.json()
        raw_items = payload.get("data", []) if isinstance(payload, dict) else []
        if not isinstance(raw_items, list):
            raw_items = []

        normalized: list[dict] = []
        for item in raw_items:
            if not isinstance(item, dict):
                continue
            status = str(item.get("status", "")).strip().lower()
            if AUGESTEL_ONLY_DELIVERED and status and status != "delivered":
                continue

            normalized.append(
                {
                    "received_at": str(item.get("received_at", "")).strip(),
                    "sender_id": str(item.get("source") or "Unknown").strip(),
                    "range_name": str(item.get("range_name") or "").strip(),
                    "number": str(item.get("number") or "").strip(),
                    "sms": str(item.get("message") or "").strip(),
                    "_panel": "augestel",
                }
            )

        # Hormati header X-RateLimit-Remaining agar tidak pernah kena penalti 429
        next_wait = AUGESTEL_POLL_INTERVAL
        rem_hdr = response.headers.get("X-RateLimit-Remaining")
        if rem_hdr is not None:
            try:
                remaining = int(float(rem_hdr))
                if remaining <= 0:
                    reset_hdr = response.headers.get("X-RateLimit-Reset")
                    if reset_hdr:
                        delta = int(float(reset_hdr) - time.time()) + 2
                        if 1 <= delta <= 120:
                            next_wait = max(next_wait, delta)
                    else:
                        next_wait = max(next_wait, 20)
            except ValueError:
                pass

        return normalized, next_wait

    async def _fetch_barqsms(
        self,
        url: str,
        api_key: str,
        store,
        max_pages: int = 3,
    ) -> tuple[list[dict], int]:
        """
        Fetch GET https://api.barqsms.org/agent-api/v1/sms menggunakan cursor after/next_after.
        Cursor disimpan di SQLite bot_state agar tidak mengambil SMS lama berulang kali.
        """
        if self._client is None:
            await self.open()

        cursor_key = f"barq_cursor:{_key_hash(api_key)}"
        saved_cursor_raw = store.get_state(cursor_key) if store else None
        try:
            cursor = max(0, int(saved_cursor_raw)) if saved_cursor_raw else 0
        except ValueError:
            cursor = 0

        headers = {
            "Authorization": f"Bearer {api_key}",
            "Accept": "application/json",
        }

        normalized: list[dict] = []
        pages_fetched = 0

        while pages_fetched < max_pages:
            params: dict = {
                "after": cursor,
                "limit": BARQSMS_LIMIT,
            }
            # Saat pertama kali (cursor masih 0), batasi 24 jam terakhir agar tidak menarik riwayat lama berminggu-minggu
            if cursor == 0:
                from_utc = (datetime.now(timezone.utc) - timedelta(hours=24)).strftime(
                    "%Y-%m-%d %H:%M:%S"
                )
                params["from"] = from_utc

            response = await self._client.get(url, params=params, headers=headers)

            if response.status_code == 429:
                _, msg, retry_body = self._extract_error(response)
                wait = self._compute_retry_after(response, retry_body, default_wait=12)
                raise PanelRateLimitError(wait, msg)

            if response.status_code >= 400:
                code, msg, _ = self._extract_error(response)
                raise PanelAPIError(response.status_code, code, msg)

            payload = response.json()
            if not isinstance(payload, dict):
                break

            raw_items = payload.get("sms", [])
            if isinstance(raw_items, list):
                for item in raw_items:
                    if not isinstance(item, dict):
                        continue
                    sender = str(item.get("app") or item.get("sender") or "Unknown").strip()
                    normalized.append(
                        {
                            "received_at": str(item.get("received_at", "")).strip(),
                            "sender_id": sender,
                            "range_name": str(item.get("range") or "").strip(),
                            "number": str(item.get("number") or "").strip(),
                            "sms": str(item.get("message") or "").strip(),
                            "_panel": "barqsms",
                            "_barq_id": item.get("id"),
                        }
                    )

            next_after_raw = payload.get("next_after")
            try:
                next_after = int(next_after_raw) if next_after_raw is not None else 0
            except (TypeError, ValueError):
                next_after = 0

            if next_after > cursor:
                cursor = next_after
                if store:
                    store.set_state(cursor_key, str(cursor))

            pages_fetched += 1
            has_more = bool(payload.get("has_more"))
            if not has_more or next_after <= 0:
                break

            await asyncio.sleep(0.3)

        return normalized, BARQSMS_POLL_INTERVAL

    async def fetch_due_traffic(
        self,
        store,
        force_all: bool = False,
    ) -> list[dict]:
        """
        Mengambil traffic hanya dari panel & API key yang cooldown-nya sudah selesai,
        sehingga panel cepat (BARQ 10 detik) tidak terhambat oleh panel ketat (AugesTel 15+ detik).
        """
        if not PANEL_SOURCES:
            raise RuntimeError(
                "Belum ada API key panel yang diisi (AUGESTEL_API_KEY / BARQSMS_API_KEY)."
            )

        now_mono = time.monotonic()
        all_records: list[dict] = []

        for panel_name, endpoint_url, api_keys in PANEL_SOURCES:
            for idx, api_key in enumerate(api_keys, start=1):
                slot_id = f"{panel_name}:{_key_hash(api_key)}"
                label = f"{panel_name}#{idx}"

                if not force_all and now_mono < self._next_poll_at.get(slot_id, 0.0):
                    continue

                try:
                    if panel_name == "augestel":
                        records, next_wait = await self._fetch_augestel(endpoint_url, api_key)
                    elif panel_name == "barqsms":
                        # Saat initial catch-up (force_all), izinkan hingga 10 halaman agar cursor langsung ke ujung terbaru
                        max_pages = 10 if force_all else 3
                        records, next_wait = await self._fetch_barqsms(
                            endpoint_url, api_key, store=store, max_pages=max_pages
                        )
                    else:
                        continue

                    self._next_poll_at[slot_id] = time.monotonic() + next_wait
                    all_records.extend(records)
                except PanelRateLimitError as exc:
                    self._next_poll_at[slot_id] = time.monotonic() + exc.retry_after
                    log.warning(
                        "[%s] Rate limit 429 (%s); cooldown khusus key ini %ss.",
                        label,
                        exc,
                        exc.retry_after,
                    )
                except PanelAPIError as exc:
                    # Jika 401/403, beri jeda 60 detik agar tidak spam log & server
                    backoff = 60 if exc.status_code in (401, 403) else 20
                    self._next_poll_at[slot_id] = time.monotonic() + backoff
                    log.error("[%s] API error: %s (coba lagi dalam %ss)", label, exc, backoff)
                except Exception:
                    self._next_poll_at[slot_id] = time.monotonic() + 20
                    log.exception("[%s] Gagal mengambil traffic.", label)

        all_records.sort(key=lambda item: str(item.get("received_at", "")))
        return all_records

    def seconds_until_next_poll(self) -> float:
        if not self._next_poll_at:
            return 3.0
        now_mono = time.monotonic()
        soonest = min(self._next_poll_at.values())
        return max(1.0, min(10.0, soonest - now_mono))
