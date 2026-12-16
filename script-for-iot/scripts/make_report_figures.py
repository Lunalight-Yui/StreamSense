"""Buat gambar arsitektur dan diagram sesi untuk laporan final."""
from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

BASE = Path(__file__).resolve().parent.parent
OUT = BASE / "docs" / "figures"
OUT.mkdir(parents=True, exist_ok=True)

INK = "#1f2937"
MUTED = "#475569"
DEVICE = "#dcfce7"
DEVICE_EDGE = "#16a34a"
TRANSPORT = "#dbeafe"
TRANSPORT_EDGE = "#2563eb"
SERVER = "#ede9fe"
SERVER_EDGE = "#7c3aed"
PRESENT = "#fef3c7"
PRESENT_EDGE = "#d97706"
EXTERNAL = "#fce7f3"
EXTERNAL_EDGE = "#db2777"


def box(
    ax,
    x: float,
    y: float,
    w: float,
    h: float,
    text: str,
    face: str,
    edge: str,
    size: float = 11,
    weight: str = "normal",
) -> None:
    patch = FancyBboxPatch(
        (x, y),
        w,
        h,
        boxstyle="round,pad=0.35,rounding_size=1.1",
        linewidth=1.6,
        facecolor=face,
        edgecolor=edge,
        zorder=3,
    )
    ax.add_patch(patch)
    ax.text(
        x + w / 2,
        y + h / 2,
        text,
        ha="center",
        va="center",
        fontsize=size,
        color=INK,
        fontweight=weight,
        zorder=4,
        linespacing=1.35,
    )


def arrow(
    ax,
    start: tuple[float, float],
    end: tuple[float, float],
    label: str = "",
    style: str = "->",
    rad: float = 0.0,
    size: float = 9,
    label_offset: float = 1.8,
) -> None:
    ax.add_patch(
        FancyArrowPatch(
            start,
            end,
            arrowstyle=style,
            mutation_scale=15,
            linewidth=1.5,
            color=MUTED,
            connectionstyle=f"arc3,rad={rad}",
            zorder=2,
        )
    )
    if label:
        mx = (start[0] + end[0]) / 2
        my = (start[1] + end[1]) / 2 + label_offset
        ax.text(
            mx,
            my,
            label,
            ha="center",
            va="center",
            fontsize=size,
            color=MUTED,
            zorder=5,
            bbox=dict(boxstyle="round,pad=0.25", facecolor="white", edgecolor="none", alpha=0.92),
            linespacing=1.3,
        )


def architecture() -> None:
    fig, ax = plt.subplots(figsize=(8.6, 5.5), dpi=220)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")

    # Lapisan
    ax.text(2.3, 92, "PERANGKAT", fontsize=7.5, color="#94a3b8", rotation=90, va="center")
    ax.text(2.3, 67, "TRANSPORT", fontsize=7.5, color="#94a3b8", rotation=90, va="center")
    ax.text(2.3, 44, "SERVER", fontsize=7.5, color="#94a3b8", rotation=90, va="center")
    ax.text(2.3, 14, "PRESENTASI", fontsize=7.5, color="#94a3b8", rotation=90, va="center")

    box(ax, 33, 82, 34, 12, "ESP32 + simulator\n6 sensor  |  4 aktuator", DEVICE, DEVICE_EDGE, 10.5, "bold")
    box(ax, 36, 61, 28, 9, "MQTT Broker\nHiveMQ publik / Mosquitto", TRANSPORT, TRANSPORT_EDGE, 10)

    # Server
    box(ax, 16, 30, 68, 21, "", SERVER, SERVER_EDGE, 11)
    ax.text(50, 48.5, "Server FastAPI (Python)", ha="center", fontsize=11, fontweight="bold", color=INK)
    box(ax, 18.5, 33, 14, 9.5, "State\nmanager", "white", SERVER_EDGE, 8.5)
    box(ax, 34.5, 33, 14, 9.5, "Scoring\n+ ML", "white", SERVER_EDGE, 8.5)
    box(ax, 50.5, 33, 14, 9.5, "SQLite\n(readings, sessions)", "white", SERVER_EDGE, 8)
    box(ax, 66.5, 33, 15, 9.5, "WebSocket\nhub", "white", SERVER_EDGE, 8.5)

    box(ax, 8, 8, 27, 11, "Dashboard browser\nChart.js + WebSocket", PRESENT, PRESENT_EDGE, 9.5)
    box(ax, 42, 8, 21, 11, "OBS Studio\nWebSocket v5", EXTERNAL, EXTERNAL_EDGE, 9.5)
    box(ax, 70, 8, 22, 11, "Discord\nwebhook", EXTERNAL, EXTERNAL_EDGE, 9.5)

    arrow(ax, (50, 82), (50, 70.3), "publish sensors (JSON)  ↑\nsubscribe cmd / onair  ↓", style="<->", label_offset=0.2)
    arrow(ax, (50, 61), (50, 51.4), "subscribe / publish", label_offset=0.4)
    arrow(ax, (29, 30), (21.5, 19.4), "WebSocket\nstate real-time", label_offset=1.0)
    arrow(ax, (58, 30), (52.5, 19.4), "event stream/record", style="<->", label_offset=0.9)
    arrow(ax, (72, 30), (81, 19.4), "alert & laporan sesi", label_offset=0.8)

    fig.tight_layout(pad=0.2)
    fig.savefig(OUT / "architecture.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def session_flow() -> None:
    fig, ax = plt.subplots(figsize=(8.6, 4.5), dpi=220)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")

    box(ax, 5, 58, 23, 16, "IDLE\nmenunggu data", "#f1f5f9", "#64748b", 10.5, "bold")
    box(ax, 39, 58, 23, 16, "SESI AKTIF\nskor & alert berjalan", "#dcfce7", "#16a34a", 10.5, "bold")
    box(ax, 74, 58, 22, 16, "SELESAI\nringkasan sesi", "#ede9fe", "#7c3aed", 10.5, "bold")

    arrow(ax, (28.3, 66), (38.7, 66), "PIR mendeteksi kehadiran\natau ON AIR dimulai", label_offset=2.0, size=8)
    arrow(ax, (62.3, 66), (73.7, 66), "absen ≥ 90 detik (tidak ON AIR)\natau tombol Akhiri Sesi", label_offset=2.0, size=8)
    arrow(ax, (84, 57.7), (17, 47.5), "ringkasan disimpan ke SQLite + Discord,\nsistem siap memulai sesi baru", rad=-0.22, label_offset=-4.5, size=8)

    # Self loop
    ax.add_patch(
        FancyArrowPatch(
            (55, 74.5),
            (46, 74.5),
            arrowstyle="->",
            mutation_scale=15,
            linewidth=1.5,
            color=MUTED,
            connectionstyle="arc3,rad=-1.3",
            zorder=2,
        )
    )
    ax.text(50.5, 84.5, "setiap bacaan: skor, alert,\naktuator, update WebSocket", ha="center", fontsize=8, color=MUTED)

    # Aturan
    panel = FancyBboxPatch(
        (14, 5),
        72,
        32,
        boxstyle="round,pad=0.4,rounding_size=1.4",
        linewidth=1.2,
        facecolor="#f8fafc",
        edgecolor="#cbd5e1",
        zorder=1,
    )
    ax.add_patch(panel)
    ax.text(18, 32, "Aturan penting", fontsize=10, fontweight="bold", color=INK)
    rules = [
        "• Jarak ke layar < 40 cm selama 3 detik → alert postur + buzzer.",
        "• Duduk ≥ 60 menit → pengingat istirahat, diulang setiap 20 menit.",
        "• Meninggalkan area ≥ 30 detik lalu kembali → dihitung sebagai istirahat.",
        "• ON AIR menjaga sesi tetap aktif meskipun sensor tidak mendeteksi orang.",
    ]
    for i, rule in enumerate(rules):
        ax.text(18, 26 - i * 5.2, rule, fontsize=8.2, color=MUTED)

    fig.tight_layout(pad=0.2)
    fig.savefig(OUT / "session_flow.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    architecture()
    session_flow()
    print(f"Gambar disimpan di {OUT}")
