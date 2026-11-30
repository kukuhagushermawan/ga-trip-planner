"""
LANGKAH 1 (BENTUK) - MASUKAN PENGGUNA
Mengubah masukan mentah (dari terminal atau dari UI web) menjadi TripInput dan GAConfig.
Bentuknya satu kamus yang sama untuk keduanya, supaya aturan baca dan pesan galat tidak berbeda:

  {
    "titik_awal": "ID007",            ID atau nama persis
    "kunjungi_titik_awal": false,
    "anggaran": 1000000,              Rp, rombongan
    "hari": 3,
    "hari_mulai": "senin",            nama hari atau 0..6 (0 = Minggu)
    "jam": ["09:00", "17:00"],        satu pasang untuk semua hari, atau daftar pasangan per hari
    "dewasa": 2, "anak": 0,
    "moda": "taksi",                  taksi | mobil | motor
    "minat": {"museum": 1, "history": 0.5},
    "wajib": ["ID028"], "hindari": [],
    "min_per_hari": null, "maks_per_hari": null,
    "kunci": [["ID007", 1]],          simpan sebagian: [tempat, hari ke-], urutan = urutan kunjungan
    "ga": {"seed": 42, "populasi": 100, "generasi": 200}
  }

Aturan isi (anggaran > 0, jam selesai > mulai, dst.) diperiksa oleh kapasitas.validate_input;
modul ini hanya memastikan bentuknya bisa dibaca.
"""
from .algoritma import GAConfig, validate_config
from .data import cari_destinasi
from .kapasitas import TripInput
from .konfigurasi import HARI


def parse_jam(teks):
    """'09:00', '9.30', atau '17' -> menit sejak 00.00."""
    t = str(teks).strip().replace(".", ":")
    h, _, m = t.partition(":")
    try:
        return int(h) * 60 + int(m or 0)
    except ValueError:
        raise ValueError(f"jam '{teks}' tidak terbaca (pakai HH:MM)") from None


def format_jam(menit):
    return f"{menit // 60:02d}.{menit % 60:02d}"


def parse_hari(nilai):
    """Nama hari ('senin') atau angka 0..6 -> hari kalender (0 = Minggu)."""
    t = str(nilai).strip().lower()
    if t.isdigit():
        return int(t)
    if t in HARI:
        return HARI.index(t)
    raise ValueError(f"hari mulai '{nilai}' tidak dikenal (pakai {', '.join(HARI)})")


def parse_tags(teks):
    """'museum=1,history=0.5' -> {'museum': 1.0, 'history': 0.5}; tag tanpa angka berbobot 1."""
    bobot = {}
    for pasangan in filter(None, (p.strip() for p in teks.split(","))):
        tag, _, w = pasangan.partition("=")
        bobot[tag.strip()] = float(w) if w else 1.0
    return bobot


def _bulat(data, kunci, bawaan):
    nilai = data.get(kunci, bawaan)
    if nilai is None or nilai == "":
        return None
    try:
        return int(nilai)
    except (TypeError, ValueError):
        raise ValueError(f"{kunci.replace('_', ' ')} harus bilangan bulat") from None


def _jam_per_hari(jam, hari):
    if not jam:
        return None
    if isinstance(jam[0], (str, int)):  # satu pasangan untuk semua hari
        jam = [jam] * hari
    return [(parse_jam(a), parse_jam(b)) for a, b in jam]


def trip_dari_dict(data, dataset):
    """Kamus masukan -> TripInput. Destinasi boleh ditulis dengan ID atau nama persis."""

    def cari(kunci):
        return cari_destinasi(dataset, kunci).index

    if not data.get("titik_awal"):
        raise ValueError("Masukan tidak valid: titik awal wajib dipilih")
    hari = _bulat(data, "hari", 5)
    minat = {str(t): float(w) for t, w in (data.get("minat") or {}).items()}
    return TripInput(
        budget=_bulat(data, "anggaran", 1_000_000),
        days=hari,
        start_day=parse_hari(data.get("hari_mulai", "senin")),
        hours=_jam_per_hari(data.get("jam"), hari),
        adults=_bulat(data, "dewasa", 2),
        children=_bulat(data, "anak", 0),
        start=cari(data["titik_awal"]),
        visit_start=bool(data.get("kunjungi_titik_awal", False)),
        mode=str(data.get("moda", "taksi")),
        tag_weights=minat,
        mandatory=tuple(cari(k) for k in data.get("wajib") or ()),
        avoid=tuple(cari(k) for k in data.get("hindari") or ()),
        min_per_day=_bulat(data, "min_per_hari", None),
        max_per_day=_bulat(data, "maks_per_hari", None),
        locked=tuple((cari(k), int(d)) for k, d in data.get("kunci") or ()),
    )


def config_dari_dict(data):
    """Bagian "ga" kamus masukan -> GAConfig (nilai yang tidak diisi memakai bawaan rancangan)."""
    ga = data.get("ga") or {}
    cfg = GAConfig()
    hasil = GAConfig(
        pop_size=int(ga.get("populasi", cfg.pop_size)),
        generations=int(ga.get("generasi", cfg.generations)),
        crossover_rate=float(ga.get("pc", cfg.crossover_rate)),
        mutation_rate=float(ga.get("pm", cfg.mutation_rate)),
        elite=int(ga.get("elit", cfg.elite)),
        tournament_k=int(ga.get("turnamen", cfg.tournament_k)),
        stagnation_limit=int(ga.get("stagnasi", cfg.stagnation_limit)),
        seed=int(ga.get("seed", cfg.seed)),
        local_search=bool(ga.get("pencarian_lokal", cfg.local_search)),
    )
    validate_config(hasil)
    return hasil
