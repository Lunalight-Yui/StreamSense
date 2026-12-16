"""Notifikasi Discord lewat webhook."""
from __future__ import annotations

import logging
import threading
import time
from typing import Any

import requests

from .config import Settings

log = logging.getLogger(__name__)

COLORS = {
    "info": 0x3498DB,
    "warning": 0xF1C40F,
    "critical": 0xE74C3C,
    "success": 0x2ECC71,
    "studio": 0x9B59B6,
}


def _fmt_duration(seconds: float) -> str:
    total = max(0, int(seconds))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours}j {minutes}m {secs}s"
    if minutes:
        return f"{minutes}m {secs}s"
    return f"{secs}s"


class DiscordNotifier:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.enabled = bool(settings.discord_enabled and settings.discord_webhook_url)
        # webhook kedua khusus error device (opsional, anti-spam 5 menit)
        self.error_enabled = bool(settings.error_webhook_url)
        self._cooldowns: dict[str, float] = {}
        self._error_cooldowns: dict[str, float] = {}
        self._lock = threading.Lock()
        if settings.discord_enabled and not settings.discord_webhook_url:
            log.warning("DISCORD_ENABLED=true tapi DISCORD_WEBHOOK_URL kosong.")
        if not self.error_enabled:
            log.info("Webhook error device belum dikonfigurasi (ERROR_WEBHOOK_URL kosong).")

    # ------------------------------------------------------------------ send
    def _payload(
        self,
        *,
        title: str,
        description: str = "",
        color: int = COLORS["info"],
        fields: list[dict[str, Any]] | None = None,
        footer: str = "StreamSense",
    ) -> dict[str, Any]:
        embed: dict[str, Any] = {
            "title": title,
            "color": color,
            "footer": {"text": footer},
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
        if description:
            embed["description"] = description
        if fields:
            embed["fields"] = fields
        return {"embeds": [embed]}

    def _post(self, payload: dict[str, Any], webhook: str = "main") -> bool:
        url = (
            self.settings.error_webhook_url
            if webhook == "error"
            else self.settings.discord_webhook_url
        )
        if not url:
            return False
        try:
            response = requests.post(
                url,
                json=payload,
                timeout=8,
                headers={"User-Agent": "StreamSense/0.1"},
            )
            if response.status_code >= 300:
                log.warning(
                    "Discord webhook (%s) gagal: HTTP %s %s",
                    webhook,
                    response.status_code,
                    response.text[:200],
                )
                return False
            return True
        except requests.RequestException as exc:
            log.warning("Discord webhook (%s) error: %s", webhook, exc)
            return False

    def _post_async(self, payload: dict[str, Any], webhook: str = "main") -> None:
        if webhook == "error" and not self.error_enabled:
            return
        if webhook == "main" and not self.enabled:
            return
        threading.Thread(
            target=self._post, args=(payload, webhook), daemon=True
        ).start()

    def test(self) -> tuple[bool, str]:
        if not self.enabled:
            return False, "Discord webhook belum dikonfigurasi."
        ok = self._post(
            self._payload(
                title="StreamSense siap",
                description="Tes koneksi berhasil. Dashboard akan mengirim alert dan laporan sesi ke channel ini.",
                color=COLORS["success"],
            )
        )
        return ok, "Terkirim." if ok else "Gagal mengirim. Cek URL webhook."

    # ---------------------------------------------------------------- events
    def alert(self, alert: dict[str, Any]) -> None:
        if not self.enabled:
            return
        key = str(alert.get("id", "alert"))
        now = time.time()
        with self._lock:
            last = self._cooldowns.get(key, 0)
            if now - last < self.settings.discord_alert_cooldown_sec:
                return
            self._cooldowns[key] = now
        severity = alert.get("severity", "info")
        self._post_async(
            self._payload(
                title=f"StreamSense - {severity.upper()}",
                description=str(alert.get("message", "")),
                color=COLORS.get(severity, COLORS["info"]),
                fields=(
                    [{"name": "Saran", "value": str(alert.get("hint")), "inline": False}]
                    if alert.get("hint")
                    else None
                ),
            )
        )

    def on_air(self, active: bool, ready: int) -> None:
        if not self.enabled:
            return
        self._post_async(
            self._payload(
                title="LIVE dimulai" if active else "LIVE selesai",
                description=(
                    "Lampu ON AIR menyala. Selamat streaming!"
                    if active
                    else "Lampu ON AIR dimatikan. Ringkasan sesi dikirim terpisah."
                ),
                color=COLORS["critical"] if active else COLORS["info"],
                fields=[{"name": "Ready score", "value": f"{ready}/100", "inline": True}],
            )
        )

    def session_summary(self, summary: dict[str, Any]) -> None:
        if not self.enabled:
            return
        fields = [
            {"name": "Durasi", "value": _fmt_duration(summary.get("duration_sec", 0)), "inline": True},
            {"name": "Rata-rata suhu", "value": f"{summary.get('avg_temp', 0):.1f} C", "inline": True},
            {"name": "Rata-rata kelembapan", "value": f"{summary.get('avg_humidity', 0):.0f}%", "inline": True},
            {"name": "Rata-rata cahaya", "value": f"{summary.get('avg_lux', 0):.0f} lux", "inline": True},
            {"name": "Rata-rata noise", "value": f"{summary.get('avg_noise', 0):.1f} dB", "inline": True},
            {"name": "Noise puncak", "value": f"{summary.get('peak_noise', 0):.1f} dB", "inline": True},
            {"name": "Alert postur", "value": str(summary.get("posture_alerts", 0)), "inline": True},
            {"name": "Jeda/istirahat", "value": str(summary.get("breaks", 0)), "inline": True},
            {"name": "Skor kesehatan", "value": f"{summary.get('health_score', 0):.0f}/100", "inline": True},
        ]
        self._post_async(
            self._payload(
                title="Laporan sesi StreamSense",
                description=(
                    f"Sesi selesai ({summary.get('reason', 'selesai')}). "
                    f"Rata-rata ready score {summary.get('ready_score', 0):.0f}/100."
                ),
                color=COLORS["studio"],
                fields=fields,
            )
        )

    # ------------------------------------------------------------ error device
    def device_error(self, device: str, error: str) -> bool:
        """Kirim error device ke webhook error (dipisah dari alert).

        Dedup: error yang SAMA dari device yang sama hanya dikirim ulang
        setelah error_cooldown_sec (default 5 menit) supaya tidak spam.
        Return True kalau kiriman dilakukan.
        """
        if not self.error_enabled:
            return False
        key = f"{device}:{error[:120]}"
        now = time.time()
        with self._lock:
            last = self._error_cooldowns.get(key, 0.0)
            if now - last < self.settings.error_cooldown_sec:
                return False
            self._error_cooldowns[key] = now
        self._post_async(
            {
                "embeds": [
                    {
                        "title": "StreamSense - ERROR DEVICE",
                        "description": f"Device **{device}** mengalami error.",
                        "color": 0xE74C3C,
                        "fields": [
                            {"name": "Error", "value": error[:1000], "inline": False},
                        ],
                        "footer": {"text": "StreamSense error monitor"},
                        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    }
                ]
            },
            webhook="error",
        )
        return True
