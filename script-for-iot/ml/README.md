# ML risiko kelelahan

Model ini opsional. Tanpa model, dashboard memakai heuristic yang sudah ada di
`app/scoring.py`. Kalau model tersedia, `app/fatigue.py` otomatis memuatnya dan
badge di kartu kesehatan berubah menjadi **Model ML**.

## Kenapa sintetis?

Data sesi asli belum ada sebelum alat dipakai. Dataset sintetis membuat pipeline
latih, evaluasi, simpan model, dan inferensi bisa diuji sekarang. Setelah beberapa
sesi nyata, export CSV dari dashboard lalu ganti dataset dengan data asli.

## Jalankan

```bash
cd script-for-iot
source .venv/bin/activate
pip install -r requirements-ml.txt

python -m ml.generate_dataset
python -m ml.train
```

Model tersimpan di `ml/artifacts/fatigue_model.joblib` dan otomatis dipakai
setelah server di-restart.

## Fitur model

- `session_minutes`
- `avg_temp`
- `avg_humidity`
- `avg_air`
- `avg_noise`
- `posture_alerts`
- `breaks`

Target: `fatigue_risk` 0-100.

## Catatan

- Ini bukan alat diagnosis medis.
- Data sintetis hanya untuk demonstrasi pipeline.
- Retraining dengan data asli lebih bermakna daripada mengejar skor tinggi di
  data sintetis.
