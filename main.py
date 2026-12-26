import asyncio
import gc
import html
import logging
from datetime import datetime
import httpx
from telegram import Update
from telegram.ext import Application, CallbackQueryHandler, CommandHandler, ContextTypes

from config import (
    AUGESTEL_POLL_INTERVAL,
    AUGESTEL_TYPE,
    AUTO_LIVE_ENABLED,
    AUTO_LIVE_SKIP_EMPTY,
    AUTO_LIVE_TIMES,
    BARQSMS_POLL_INTERVAL,
    BOT_TOKEN,
    CHAT_IDS,
    FORWARD_CHAT_ID,
    OWNER_IDS,
    PANEL_SOURCES,
    SKIP_INITIAL_BACKLOG,
)
from database import SeenStore, get_local_tz
from formatter import format_live_report, format_notification
from panels import MultiPanelClient

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger("sms-sender-p2")

TELEGRAM_API_BASE = f"https://api.telegram.org/bot{BOT_TOKEN}"

_WORKING_STRATEGY: str | None = None
_LOGGED_PROBE_RESULTS = False

_STRATEGY_ORDER = [
    "sendRichMessage_rich_typed",
    "sendRichMessage_blocks_typed",
    "sendMessage_rich_typed",
    "sendRichMessage_rich_plain",
    "sendRichMessage_blocks_plain",
    "sendMessage_rich_plain",
    "html_fallback",
]


def _new_tg_http() -> httpx.AsyncClient:
    return httpx.AsyncClient(timeout=httpx.Timeout(25.0, connect=10.0))


async def _post_telegram(
    tg_http: httpx.AsyncClient,
    method: str,
    payload: dict,
) -> tuple[bool, int, dict]:
    resp = await tg_http.post(f"{TELEGRAM_API_BASE}/{method}", json=payload)
    try:
        data = resp.json()
    except Exception:
        data = {"ok": False, "description": resp.text[:300]}
    ok = resp.status_code == 200 and bool(data.get("ok"))
    return ok, resp.status_code, data


def _build_strategy_request(
    strategy: str,
    chat_id: str | int,
    formatted: dict,
    reply_markup: dict | None,
    reply_to_message_id: int | None = None,
) -> tuple[str, dict]:
    base: dict = {"chat_id": chat_id}
    if reply_markup is not None:
        base["reply_markup"] = reply_markup
    if reply_to_message_id is not None:
        base["reply_to_message_id"] = reply_to_message_id

    if strategy == "sendRichMessage_rich_typed":
        return "sendRichMessage", {**base, "rich_message": formatted["rich_typed"]}
    if strategy == "sendRichMessage_blocks_typed":
        return "sendRichMessage", {**base, "blocks": formatted["rich_typed"]["blocks"]}
    if strategy == "sendMessage_rich_typed":
        return "sendMessage", {**base, "rich_message": formatted["rich_typed"]}
    if strategy == "sendRichMessage_rich_plain":
        return "sendRichMessage", {**base, "rich_message": formatted["rich_plain"]}
    if strategy == "sendRichMessage_blocks_plain":
        return "sendRichMessage", {**base, "blocks": formatted["rich_plain"]["blocks"]}
    if strategy == "sendMessage_rich_plain":
        return "sendMessage", {**base, "rich_message": formatted["rich_plain"]}

    return "sendMessage", {
        **base,
        "text": formatted["html_fallback"],
        "parse_mode": "HTML",
        "disable_web_page_preview": True,
    }


async def send_rich_payload(
    tg_http: httpx.AsyncClient,
    chat_id: str | int,
    formatted: dict,
    markup_builder=None,
    reply_to_message_id: int | None = None,
    lock_strategy: bool = True,
) -> dict:
    global _WORKING_STRATEGY, _LOGGED_PROBE_RESULTS

    if _WORKING_STRATEGY:
        candidates = [_WORKING_STRATEGY] + [
            s for s in _STRATEGY_ORDER if s != _WORKING_STRATEGY
        ]
    else:
        candidates = list(_STRATEGY_ORDER)

    probe_errors: list[str] = []

    for strategy in candidates:
        use_style = True
        while True:
            markup = markup_builder(use_style) if markup_builder else None
            method, payload = _build_strategy_request(
                strategy=strategy,
                chat_id=chat_id,
                formatted=formatted,
                reply_markup=markup,
                reply_to_message_id=reply_to_message_id,
            )
            ok, status_code, data = await _post_telegram(tg_http, method, payload)
            if ok:
                if lock_strategy and _WORKING_STRATEGY != strategy:
                    _WORKING_STRATEGY = strategy
                    log.info("Mode pengiriman Telegram aktif: %s", strategy)
                    if (
                        strategy == "html_fallback"
                        and probe_errors
                        and not _LOGGED_PROBE_RESULTS
                    ):
                        _LOGGED_PROBE_RESULTS = True
                        log.warning(
                            "Mode rich_message belum diterima Bot API; beralih ke HTML expandable. Detail probe: %s",
                            " | ".join(probe_errors),
                        )
                return data

            desc = str(data.get("description", f"HTTP {status_code}"))

            if status_code == 429:
                retry_after = int(data.get("parameters", {}).get("retry_after", 5)) + 1
                log.warning("Telegram flood limit; menunggu %s detik.", retry_after)
                await asyncio.sleep(retry_after)
                continue

            if status_code == 400 and use_style and "style" in desc.lower():
                log.warning("Style tombol tidak diterima (%s); kirim tanpa warna.", desc)
                use_style = False
                continue

            if status_code == 400 and reply_to_message_id and "reply" in desc.lower():
                reply_to_message_id = None
                continue

            probe_errors.append(f"{strategy} -> {status_code}: {desc}")
            break

    raise RuntimeError(f"Semua metode kirim Telegram gagal: {' | '.join(probe_errors)}")


async def broadcast_sms(
    tg_http: httpx.AsyncClient,
    formatted: dict,
) -> int:
    """Kirim SMS ke semua Chat ID yang terdaftar di TELEGRAM_CHAT_ID."""
    markup_builder = lambda use_style: SeenStore.build_reply_markup_dict(
        otp_display=formatted["otp_display"],
        otp_copy=formatted["otp_copy"],
        sms_body=formatted["sms_body"],
        use_style=use_style,
    )

    success_count = 0
    for idx, target_chat_id in enumerate(CHAT_IDS):
        try:
            await send_rich_payload(
                tg_http=tg_http,
                chat_id=target_chat_id,
                formatted=formatted,
                markup_builder=markup_builder,
                lock_strategy=True,
            )
            success_count += 1
        except Exception as exc:
            log.error("Gagal mengirim SMS ke chat_id %s: %s", target_chat_id, exc)
        if idx + 1 < len(CHAT_IDS):
            await asyncio.sleep(0.25)

    return success_count


async def broadcast_live_report(
    tg_http: httpx.AsyncClient,
    report: dict,
) -> int:
    """Kirim laporan Live Traffic (tanpa tombol refresh) ke semua grup di TELEGRAM_CHAT_ID."""
    success_count = 0
    for idx, target_chat_id in enumerate(CHAT_IDS):
        try:
            await send_rich_payload(
                tg_http=tg_http,
                chat_id=target_chat_id,
                formatted=report,
                markup_builder=None,
                lock_strategy=False,
            )
            success_count += 1
        except Exception as exc:
            log.error(
                "Gagal mengirim laporan auto /live ke chat_id %s: %s",
                target_chat_id,
                exc,
            )
        if idx + 1 < len(CHAT_IDS):
            await asyncio.sleep(0.35)

    return success_count


async def perform_soft_refresh(app: Application):
    """
    Soft Refresh tanpa mematikan container Railway:
    1. Tutup & buka ulang koneksi HTTP Telegram dan panel SMS secara aman (pakai lock).
    2. Jalankan pemeliharaan SQLite (hapus statistik > 7 hari + PRAGMA optimize).
    3. Jalankan garbage collection memori Python.
    """
    http_lock: asyncio.Lock = app.bot_data["http_lock"]
    async with http_lock:
        old_tg: httpx.AsyncClient | None = app.bot_data.get("tg_http")
        if old_tg is not None:
            try:
                await old_tg.aclose()
            except Exception as exc:
                log.warning("Gagal menutup tg_http lama saat soft refresh: %s", exc)
        app.bot_data["tg_http"] = _new_tg_http()

        panel_client: MultiPanelClient | None = app.bot_data.get("panel_client")
        if panel_client is not None:
            await panel_client.soft_refresh()

    store: SeenStore = app.bot_data["store"]
    store.maintenance()
    gc.collect()
    log.info("Soft Refresh berkala selesai (0 detik downtime).")


async def auto_live_scheduler_loop(app: Application):
    """
    Kirim otomatis laporan Live Traffic 4x sehari (default 06:00, 12:00, 18:00, 23:59 WIB)
    ke semua grup di TELEGRAM_CHAT_ID, lalu jalankan Soft Refresh.
    """
    if not AUTO_LIVE_ENABLED:
        log.info("Auto-kirim Live Traffic dinonaktifkan (AUTO_LIVE_ENABLED=false).")
        return

    schedule_labels = ", ".join(f"{h:02d}:{m:02d}" for h, m in AUTO_LIVE_TIMES)
    log.info(
        "Jadwal Auto Live Traffic + Soft Refresh aktif: %s (ke %d grup).",
        schedule_labels,
        len(CHAT_IDS),
    )

    store: SeenStore = app.bot_data["store"]
    http_lock: asyncio.Lock = app.bot_data["http_lock"]

    try:
        while True:
            now = datetime.now(get_local_tz())
            current_hm = (now.hour, now.minute)

            if current_hm in AUTO_LIVE_TIMES:
                slot_key = now.strftime("%Y-%m-%d %H:%M")
                last_slot = store.get_state("last_auto_live_slot")

                if last_slot != slot_key:
                    store.set_state("last_auto_live_slot", slot_key)
                    try:
                        stats = store.get_live_stats()
                        if AUTO_LIVE_SKIP_EMPTY and stats["total_sms"] == 0:
                            log.info(
                                "[Auto Live %s] Trafik 0 SMS; pengiriman dilewati (AUTO_LIVE_SKIP_EMPTY=true).",
                                slot_key,
                            )
                        else:
                            report = format_live_report(stats)
                            async with http_lock:
                                tg_http: httpx.AsyncClient = app.bot_data["tg_http"]
                                sent = await broadcast_live_report(tg_http, report)
                            log.info(
                                "[Auto Live %s] Laporan terkirim ke %d/%d grup (total %d SMS).",
                                slot_key,
                                sent,
                                len(CHAT_IDS),
                                stats["total_sms"],
                            )
                    except Exception:
                        log.exception(
                            "[Auto Live %s] Gagal mengirim laporan terjadwal.", slot_key
                        )

                    try:
                        await perform_soft_refresh(app)
                    except Exception:
                        log.exception(
                            "[Auto Live %s] Soft Refresh mengalami kendala.", slot_key
                        )

            await asyncio.sleep(15)
    except asyncio.CancelledError:
        log.info("Scheduler Auto Live Traffic dihentikan.")
        raise


async def poll_loop(app: Application):
    client: MultiPanelClient = app.bot_data["panel_client"]
    store: SeenStore = app.bot_data["store"]
    http_lock: asyncio.Lock = app.bot_data["http_lock"]
    await client.open()
    first_run = True

    panel_details: list[str] = []
    for name, _, keys in PANEL_SOURCES:
        if name == "augestel":
            panel_details.append(
                f"augestel={len(keys)} key ({AUGESTEL_POLL_INTERVAL}s, type={AUGESTEL_TYPE})"
            )
        elif name == "barqsms":
            panel_details.append(f"barqsms={len(keys)} key ({BARQSMS_POLL_INTERVAL}s)")
        else:
            panel_details.append(f"{name}={len(keys)} key")

    log.info(
        "Memantau panel aktif: %s | Target tujuan: %d chat | Owner: %d user",
        ", ".join(panel_details),
        len(CHAT_IDS),
        len(OWNER_IDS),
    )
    if not OWNER_IDS:
        log.warning(
            "OWNER_ID belum diatur di Railway Variables; perintah /live sementara terkunci."
        )

    try:
        while True:
            try:
                async with http_lock:
                    records = await client.fetch_due_traffic(
                        store=store,
                        force_all=first_run,
                    )

                if first_run and SKIP_INITIAL_BACKLOG and store.is_empty():
                    for item in records:
                        fp = store.fingerprint(item)
                        store.mark_seen(fp)
                        formatted = format_notification(item)
                        store.record_traffic(fp, formatted["meta"], item.get("received_at"))
                    log.info(
                        "SKIP_INITIAL_BACKLOG aktif: %d SMS lama ditandai tanpa dikirim (statistik hari ini tetap dicatat).",
                        len(records),
                    )
                    first_run = False
                    await asyncio.sleep(client.seconds_until_next_poll())
                    continue

                first_run = False

                sent_count = 0
                for item in records:
                    fingerprint = store.fingerprint(item)
                    if store.seen(fingerprint):
                        continue

                    formatted = format_notification(item)
                    async with http_lock:
                        tg_http: httpx.AsyncClient = app.bot_data["tg_http"]
                        delivered = await broadcast_sms(
                            tg_http=tg_http, formatted=formatted
                        )

                    if delivered > 0:
                        store.mark_seen(fingerprint)
                        store.record_traffic(
                            fingerprint, formatted["meta"], item.get("received_at")
                        )
                        sent_count += 1
                    await asyncio.sleep(0.35)

                if sent_count:
                    log.info(
                        "Berhasil meneruskan %d SMS baru ke %d chat Telegram.",
                        sent_count,
                        len(CHAT_IDS),
                    )

            except asyncio.CancelledError:
                log.info("Polling loop dihentikan.")
                raise
            except Exception:
                log.exception("Siklus polling/kirim gagal; akan dicoba ulang.")

            await asyncio.sleep(client.seconds_until_next_poll())
    finally:
        await client.close()


def _is_owner(user_id: int | None) -> bool:
    return bool(user_id is not None and OWNER_IDS and user_id in OWNER_IDS)


async def handle_live_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.effective_message
    user = update.effective_user
    if not message or not user:
        return

    if not _is_owner(user.id):
        if not OWNER_IDS:
            log.warning(
                "Perintah /live dari user %s ditolak karena OWNER_ID belum diisi.",
                user.id,
            )
        return

    store: SeenStore = context.application.bot_data["store"]
    http_lock: asyncio.Lock = context.application.bot_data["http_lock"]

    stats = store.get_live_stats()
    report = format_live_report(stats)

    try:
        async with http_lock:
            tg_http: httpx.AsyncClient = context.application.bot_data["tg_http"]
            await send_rich_payload(
                tg_http=tg_http,
                chat_id=message.chat_id,
                formatted=report,
                markup_builder=None,
                reply_to_message_id=message.message_id,
                lock_strategy=False,
            )
    except Exception:
        log.exception("Gagal mengirim laporan /live ke chat %s.", message.chat_id)


async def handle_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    if not query or not query.data:
        return

    if query.data.startswith("fwd:"):
        otp_code = query.data.split("fwd:", 1)[1]
        if not FORWARD_CHAT_ID:
            await query.answer(
                "FORWARD_CHAT_ID belum diatur di environment.",
                show_alert=True,
            )
            return

        http_lock: asyncio.Lock = context.application.bot_data["http_lock"]
        markup = SeenStore.build_reply_markup_dict(
            otp_display=otp_code,
            otp_copy=otp_code,
        )
        async with http_lock:
            tg_http: httpx.AsyncClient = context.application.bot_data["tg_http"]
            ok, _, data = await _post_telegram(
                tg_http,
                "sendMessage",
                {
                    "chat_id": FORWARD_CHAT_ID,
                    "text": f"<b>Kode OTP: <code>{html.escape(otp_code)}</code></b>",
                    "parse_mode": "HTML",
                    "reply_markup": markup,
                    "disable_web_page_preview": True,
                },
            )
        if ok:
            await query.answer(f"Kode {otp_code} berhasil diteruskan!")
        else:
            log.error("Gagal meneruskan kode ke %s: %s", FORWARD_CHAT_ID, data)
            await query.answer("Gagal meneruskan pesan.", show_alert=True)
        return

    await query.answer("Tombol sudah tidak aktif.", show_alert=False)


async def post_init(app: Application):
    app.bot_data["store"] = SeenStore()
    app.bot_data["http_lock"] = asyncio.Lock()
    app.bot_data["tg_http"] = _new_tg_http()
    app.bot_data["panel_client"] = MultiPanelClient()
    app.bot_data["poll_task"] = app.create_task(poll_loop(app))
    app.bot_data["scheduler_task"] = app.create_task(auto_live_scheduler_loop(app))


async def post_shutdown(app: Application):
    for key in ("scheduler_task", "poll_task"):
        task = app.bot_data.get(key)
        if task and not task.done():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
    tg_http = app.bot_data.get("tg_http")
    if tg_http is not None:
        await tg_http.aclose()
    panel_client = app.bot_data.get("panel_client")
    if panel_client is not None:
        await panel_client.close()
    store = app.bot_data.get("store")
    if store is not None:
        store.close()


def main():
    if not BOT_TOKEN or not CHAT_IDS:
        raise RuntimeError(
            "Set TELEGRAM_BOT_TOKEN dan TELEGRAM_CHAT_ID terlebih dahulu."
        )
    if not PANEL_SOURCES:
        raise RuntimeError(
            "Set minimal satu API key pada AUGESTEL_API_KEY atau BARQSMS_API_KEY."
        )

    app = (
        Application.builder()
        .token(BOT_TOKEN)
        .post_init(post_init)
        .post_shutdown(post_shutdown)
        .build()
    )
    app.add_handler(CommandHandler("live", handle_live_command))
    app.add_handler(CallbackQueryHandler(handle_callback))
    log.info(
        "Menjalankan SMS Telegram Sender Project 2 (AugesTel + BARQ SMS — v9 UI & Auto 6H)."
    )
    app.run_polling(allowed_updates=["message", "callback_query"])


if __name__ == "__main__":
    main()
