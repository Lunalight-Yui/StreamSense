"""Hitung metrik model dan buat gambar pendukung laporan."""
from __future__ import annotations

from pathlib import Path

import joblib
import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
from sklearn.metrics import mean_absolute_error, r2_score
from sklearn.model_selection import train_test_split

BASE = Path(__file__).resolve().parent.parent
ART = BASE / "ml" / "artifacts"
OUT = BASE / "docs" / "figures"
OUT.mkdir(parents=True, exist_ok=True)

INK = "#1f2937"
MUTED = "#475569"
NAVY = "#1e3a5f"
ACCENT = "#0e7490"


def model_metrics() -> None:
    data = pd.read_csv(ART / "fatigue_dataset.csv")
    loaded = joblib.load(ART / "fatigue_model.joblib")
    model = loaded["model"] if isinstance(loaded, dict) else loaded
    features = list(loaded.get("features", [])) if isinstance(loaded, dict) else []

    x = data[features].to_numpy(dtype=float)
    y = data["fatigue_risk"].to_numpy(dtype=float)
    _, x_test, _, y_test = train_test_split(x, y, test_size=0.2, random_state=42)
    pred = model.predict(x_test)
    print(f"rows={len(data)} features={features}")
    print(f"MAE={mean_absolute_error(y_test, pred):.4f}")
    print(f"R2={r2_score(y_test, pred):.4f}")
    print(f"target_range={y.min():.1f}-{y.max():.1f} mean={y.mean():.2f}")

    importance = sorted(
        zip(features, model.feature_importances_), key=lambda item: item[1]
    )
    labels = {
        "session_minutes": "Durasi sesi",
        "avg_temp": "Suhu rata-rata",
        "avg_humidity": "Kelembapan rata-rata",
        "avg_air": "Kualitas udara",
        "avg_noise": "Kebisingan",
        "posture_alerts": "Alert postur",
        "breaks": "Jumlah istirahat",
    }
    fig, ax = plt.subplots(figsize=(7.2, 3.8), dpi=220)
    colors = [NAVY if value > 0.12 else ACCENT if value > 0.05 else "#94a3b8" for _, value in importance]
    ax.barh([labels[name] for name, _ in importance], [value * 100 for _, value in importance], color=colors, height=0.62)
    for index, (_, value) in enumerate(importance):
        ax.text(value * 100 + 0.8, index, f"{value * 100:.1f}%", va="center", fontsize=8.5, color=MUTED)
    ax.set_xlabel("Kontribusi terhadap prediksi (%)", fontsize=9, color=MUTED)
    ax.set_xlim(0, max(value for _, value in importance) * 100 + 12)
    ax.tick_params(axis="both", labelsize=9, colors=INK)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    ax.spines["left"].set_color("#cbd5e1")
    ax.spines["bottom"].set_color("#cbd5e1")
    ax.grid(axis="x", color="#e2e8f0", linewidth=0.8)
    ax.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(OUT / "feature_importance.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def mqtt_sequence() -> None:
    fig, ax = plt.subplots(figsize=(8.6, 5.0), dpi=220)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")

    participants = [
        ("ESP32 /\nSimulator", 8, "#dcfce7", "#16a34a"),
        ("MQTT\nBroker", 29, "#dbeafe", "#2563eb"),
        ("Server\nFastAPI", 50, "#ede9fe", "#7c3aed"),
        ("Dashboard\nWebSocket", 71, "#fef3c7", "#d97706"),
        ("OBS /\nDiscord", 91, "#fce7f3", "#db2777"),
    ]

    for label, x, face, edge in participants:
        ax.add_patch(
            FancyBboxPatch(
                (x - 8.6, 88),
                17.2,
                9.5,
                boxstyle="round,pad=0.3,rounding_size=1.1",
                facecolor=face,
                edgecolor=edge,
                linewidth=1.5,
                zorder=3,
            )
        )
        ax.text(x, 92.7, label, ha="center", va="center", fontsize=9, fontweight="bold", color=INK, zorder=4, linespacing=1.25)
        ax.plot([x, x], [87.5, 8], color="#cbd5e1", linewidth=1.1, linestyle=(0, (4, 3)), zorder=1)

    messages = [
        (8, 29, 81, "publish sensors (JSON)"),
        (29, 50, 73, "teruskan sensors"),
        (50, 71, 65, "state real-time"),
        (50, 29, 57, "publish cmd / onair"),
        (29, 8, 49, "cmd aktuator"),
        (91, 50, 40, "event OBS / status live"),
        (50, 91, 32, "alert & ringkasan sesi"),
        (50, 50.0, 24, "simpan reading, event, session"),
    ]

    for x1, x2, y, label in messages:
        if x1 == x2:
            ax.add_patch(
                FancyArrowPatch(
                    (x1 - 3.5, y + 1.2),
                    (x1 + 3.5, y - 0.8),
                    arrowstyle="->",
                    mutation_scale=12,
                    linewidth=1.3,
                    color="#64748b",
                    connectionstyle="arc3,rad=-1.1",
                    zorder=2,
                )
            )
            ax.text(x1 + 6.0, y, label, ha="left", va="center", fontsize=8, color=MUTED)
            continue
        direction = 1 if x2 > x1 else -1
        ax.add_patch(
            FancyArrowPatch(
                (x1 + direction * 1.2, y),
                (x2 - direction * 1.2, y),
                arrowstyle="->",
                mutation_scale=12,
                linewidth=1.3,
                color="#64748b",
                zorder=2,
            )
        )
        ax.text(
            (x1 + x2) / 2,
            y + 2.2,
            label,
            ha="center",
            va="center",
            fontsize=8,
            color=MUTED,
            bbox=dict(boxstyle="round,pad=0.22", facecolor="white", edgecolor="none", alpha=0.95),
            zorder=5,
        )

    ax.text(2, 3.5, "Garis putus-putus = lifeline; panah = arah pesan. SQLite berada di dalam proses server.", fontsize=7.2, color="#94a3b8")
    fig.tight_layout(pad=0.2)
    fig.savefig(OUT / "mqtt_flow.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def erd() -> None:
    fig, ax = plt.subplots(figsize=(8.4, 4.8), dpi=220)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")

    def table(x, y, w, title, rows, color):
        row_step = 5.6
        height = 14 + len(rows) * row_step
        ax.add_patch(
            FancyBboxPatch(
                (x, y - height),
                w,
                height,
                boxstyle="round,pad=0.2,rounding_size=0.8",
                facecolor="white",
                edgecolor=color,
                linewidth=1.4,
                zorder=3,
            )
        )
        ax.add_patch(
            FancyBboxPatch(
                (x, y - 9),
                w,
                9,
                boxstyle="round,pad=0.2,rounding_size=0.8",
                facecolor=color,
                edgecolor=color,
                linewidth=1.4,
                zorder=4,
            )
        )
        ax.text(x + w / 2, y - 4.5, title, ha="center", va="center", fontsize=8.5, fontweight="bold", color="white", zorder=5)
        for index, row in enumerate(rows):
            ax.text(x + 2.2, y - 14.5 - index * row_step, row, ha="left", va="center", fontsize=6.7, color=INK, zorder=5)

    table(
        2,
        96,
        30,
        "readings",
        [
            "id  INTEGER  PK",
            "ts  REAL  indexed",
            "device_id  TEXT",
            "lux, noise_db, temp_c",
            "humidity, air_quality",
            "distance_cm, presence",
            "on_air, light_pwm, fan",
            "buzzer, ready_score",
            "health_score, fatigue_risk",
            "alerts_json  TEXT",
        ],
        "#7c3aed",
    )
    table(
        35,
        96,
        30,
        "events",
        [
            "id  INTEGER  PK",
            "ts  REAL  indexed",
            "kind  TEXT",
            "severity  TEXT",
            "message  TEXT",
        ],
        "#0e7490",
    )
    table(
        68,
        96,
        30,
        "sessions",
        [
            "id  INTEGER  PK",
            "started_at, ended_at",
            "duration_sec",
            "avg_temp, avg_humidity",
            "avg_lux, avg_noise",
            "peak_noise, posture_alerts",
            "ready_score, health_score",
            "summary_json  TEXT",
        ],
        "#b45309",
    )

    ax.text(2, 17, "Relasi logis:", fontsize=8.5, fontweight="bold", color=INK)
    ax.text(2, 12.5, "Satu sesi aktif menghasilkan banyak baris readings dan events.", fontsize=8.2, color=MUTED)
    ax.text(2, 8.2, "Saat sesi berakhir, agregat disimpan sebagai satu baris sessions.", fontsize=8.2, color=MUTED)
    ax.text(2, 3.9, "Tidak ada foreign key fisik; integritas dijaga oleh state manager.", fontsize=8.2, color=MUTED)

    fig.tight_layout(pad=0.2)
    fig.savefig(OUT / "database_schema.png", bbox_inches="tight", facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    model_metrics()
    mqtt_sequence()
    erd()
    print(f"Gambar tambahan disimpan di {OUT}")
