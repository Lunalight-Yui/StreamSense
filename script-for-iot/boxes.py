"""
boxes.py - bagian "kotak-kotak" saja (tanpa training / ML).

Hasilnya angka (dict/JSON) + gambar anotasi, supaya program lain (MQTT, dashboard,
classifier) tinggal pakai angkanya.

    pip install "opencv-python<5" numpy        # pakai OpenCV 4 (v5 tidak bawa file cascade)

    python boxes.py foto.jpg                   # 1 gambar -> JSON + foto.boxes.jpg
    python boxes.py data-training --out boxes_out   # satu folder (rekursif) -> JSON + gambar anotasi + boxes.csv
    python boxes.py live                       # webcam real-time, q untuk keluar

Pakai sebagai modul:
    from boxes import analyze
    result = analyze(frame_bgr)   # -> dict (lihat analyze.__doc__)
"""
from __future__ import annotations

import csv
import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np

GRID = 3  # 3x3 kotak
SIZE = (640, 360)  # semua frame di-resize ke ukuran ini supaya angkanya konsisten

# Ambang hasil kalibrasi dari data-training milik user (webcam 1280x720, kamar).
# Sesuaikan kalau lampu/kamera/ruangan berubah.
DARK_MEAN = 0.27       # bright_mean di bawah ini = gelap   (foto gelap = 0.22, normal 0.33-0.46)
BRIGHT_MEAN = 0.58     # bright_mean di atas ini = silau    (foto silau = 0.63-0.76)
OVEREXPOSED_FRAC = 0.12  # proporsi piksel >220 di atas ini = silau
TOO_CLOSE_RATIO = 0.62   # tinggi kotak wajah / tinggi frame di atas ini = terlalu dekat (foto dekat = 0.81, normal 0.25-0.48)

_face = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
_eye = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_eye.xml")
if _face.empty() or _eye.empty():
    sys.exit("File cascade OpenCV tidak ketemu. Pasang: pip install 'opencv-python<5'")


def analyze(frame_bgr) -> dict:
    """Analisis 1 frame. Mengembalikan dict:

    brightness: mean, std, dark_frac (piksel <40), over_frac (piksel >220), grid (3x3, 0-1)
    face: found, box [x,y,w,h] pada frame 640x360, area, cx, cy, ratio (tinggi wajah / tinggi frame)
    eyes: count, boxes
    flags: dark, overexposed, too_close  (hanya hal yang bisa dihitung pasti)

    Catatan: face.found=False BUKAN berarti tidak ada orang. Haar gagal kalau tangan menutup
    wajah, kepala miring/menunduk, atau wajah terpotong. Untuk kehadiran, pakai sensor PIR.
    """
    img = cv2.resize(frame_bgr, SIZE)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    H, W = gray.shape

    grid = [
        [round(float(gray[r * H // GRID:(r + 1) * H // GRID, c * W // GRID:(c + 1) * W // GRID].mean() / 255), 3)
         for c in range(GRID)]
        for r in range(GRID)
    ]
    b = {
        "mean": round(float(gray.mean() / 255), 3),
        "std": round(float(gray.std() / 255), 3),
        "dark_frac": round(float((gray < 40).mean()), 3),
        "over_frac": round(float((gray > 220).mean()), 3),
        "grid": grid,
    }

    faces = _face.detectMultiScale(gray, 1.1, 5, minSize=(60, 60))
    face = {"found": False, "box": None, "area": 0.0, "cx": 0.0, "cy": 0.0, "ratio": 0.0}
    eyes = []
    if len(faces):
        x, y, w, h = [int(v) for v in max(faces, key=lambda f: f[2] * f[3])]
        face = {
            "found": True,
            "box": [x, y, w, h],
            "area": round(w * h / (W * H), 3),
            "cx": round((x + w / 2) / W, 3),
            "cy": round((y + h / 2) / H, 3),
            "ratio": round(h / H, 3),
        }
        roi = gray[y:y + h // 2 + h // 8, x:x + w]  # mata ada di separuh atas wajah
        found = _eye.detectMultiScale(roi, 1.1, 6, minSize=(max(w // 10, 8),) * 2)
        eyes = [[int(x + ex), int(y + ey), int(ew), int(eh)] for ex, ey, ew, eh in found]

    flags = {
        "dark": b["mean"] < DARK_MEAN,
        "overexposed": b["mean"] > BRIGHT_MEAN or b["over_frac"] > OVEREXPOSED_FRAC,
        "too_close": face["found"] and face["ratio"] > TOO_CLOSE_RATIO,
    }
    return {"brightness": b, "face": face, "eyes": {"count": len(eyes), "boxes": eyes}, "flags": flags}


def draw(frame_bgr, result: dict):
    """Gambar grid, kotak wajah, kotak mata + label flag di frame 640x360."""
    img = cv2.resize(frame_bgr, SIZE)
    H, W = img.shape[:2]
    for i in range(1, GRID):
        cv2.line(img, (i * W // GRID, 0), (i * W // GRID, H), (120, 120, 120), 1)
        cv2.line(img, (0, i * H // GRID), (W, i * H // GRID), (120, 120, 120), 1)
    for r in range(GRID):
        for c in range(GRID):
            cv2.putText(img, f"{result['brightness']['grid'][r][c]:.2f}",
                        (c * W // GRID + 6, r * H // GRID + 16), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 255, 255), 1)
    bad = any(result["flags"].values())
    if result["face"]["found"]:
        x, y, w, h = result["face"]["box"]
        cv2.rectangle(img, (x, y), (x + w, y + h), (0, 0, 255) if bad else (0, 200, 0), 2)
        cv2.putText(img, f"ratio {result['face']['ratio']:.2f}", (x, max(y - 6, 12)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 200, 0), 1)
    for ex, ey, ew, eh in result["eyes"]["boxes"]:
        cv2.rectangle(img, (ex, ey), (ex + ew, ey + eh), (255, 200, 0), 1)
    active = [k for k, v in result["flags"].items() if v]
    if active:
        cv2.putText(img, " | ".join(active), (10, H - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 0, 255), 2)
    return img


def run_images(src: Path, out: Path | None):
    paths = [src] if src.is_file() else sorted(p for p in src.rglob("*") if p.suffix.lower() in {".jpg", ".jpeg", ".png"})
    if not paths:
        sys.exit("Tidak ada gambar.")
    rows = []
    for p in paths:
        frame = cv2.imread(str(p))
        if frame is None:
            continue
        res = analyze(frame)
        if out is None and len(paths) == 1:
            out = p.parent
        if out is not None:
            out.mkdir(parents=True, exist_ok=True)
            rel = p.relative_to(src) if src.is_dir() else Path(p.name)
            target = (out / rel).with_suffix(".boxes.jpg")
            target.parent.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(target), draw(frame, res))
        if len(paths) == 1:
            print(json.dumps(res, indent=2))
        rows.append({
            "file": str(p), "bright_mean": res["brightness"]["mean"], "over_frac": res["brightness"]["over_frac"],
            "face_found": int(res["face"]["found"]), "face_ratio": res["face"]["ratio"],
            "face_cx": res["face"]["cx"], "face_cy": res["face"]["cy"], "eyes": res["eyes"]["count"],
            "dark": int(res["flags"]["dark"]), "overexposed": int(res["flags"]["overexposed"]),
            "too_close": int(res["flags"]["too_close"]),
            "grid": json.dumps(res["brightness"]["grid"]),
        })
    if len(rows) > 1:
        dest = (out or src) / "boxes.csv"
        dest.parent.mkdir(parents=True, exist_ok=True)
        with open(dest, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        print(f"{len(rows)} gambar diproses -> {dest}")


def live(cam=0):
    cap = cv2.VideoCapture(cam)
    if not cap.isOpened():
        sys.exit("Webcam tidak bisa dibuka.")
    print("Tekan q untuk keluar.")
    last = 0.0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        res = analyze(frame)
        cv2.imshow("boxes", draw(frame, res))
        if time.time() - last > 1:  # cetak ringkas 1x per detik
            last = time.time()
            print(json.dumps({"face_ratio": res["face"]["ratio"], "bright": res["brightness"]["mean"], **res["flags"]}))
        if cv2.waitKey(1) & 0xFF == ord("q"):
            break
    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
    elif sys.argv[1] == "live":
        live()
    else:
        out = Path(sys.argv[sys.argv.index("--out") + 1]) if "--out" in sys.argv else None
        run_images(Path(sys.argv[1]), out)