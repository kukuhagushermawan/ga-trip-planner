"""
HYPERPARAMETER TUNING - random search parameter algoritma genetika

  python tuning.py                          # 60 konfigurasi x 3 skenario x 5 benih (101-105)
  python tuning.py --konfigurasi 10 --jobs 4   # versi cepat untuk mencoba

Skenario tuning sengaja berbeda dari skenario evaluasi di eksperimen.py, supaya parameter tidak dipilih
khusus untuk skenario uji. Benih tuning 101-105; benih evaluasi tetap 1-30.

Yang diacak: populasi, peluang crossover, peluang mutasi, jumlah elit, ukuran turnamen, dan faktor variasi.
Generasi = 20.000 dekode / populasi, sehingga setiap konfigurasi mendapat anggaran dekode yang sama.

Semua rencana dinilai ulang dengan faktor variasi acuan 0,7. Tanpa itu, V antar konfigurasi tidak
sebanding: faktor variasi yang besar otomatis memberi V yang besar walaupun rencananya sama.
Konfigurasi terbaik = median V tertinggi. Median dihitung per skenario (5 benih), lalu dirata-rata atas
3 skenario supaya skenario dengan skala V berbeda tidak bercampur. Seri: rata-rata V tertinggi, lalu IQR terkecil.

  python tuning.py --ringkas-saja           # meringkas ulang hasil_tuning.csv tanpa menjalankan GA lagi

Keluaran:
  hasil_tuning.csv           satu baris per jalan (konfigurasi, skenario, benih, V, W, U, J, B, detik)
  hasil_tuning_ringkas.csv   satu baris per konfigurasi (median V per skenario dan rata-ratanya, IQR, rata-rata V),
                             urut dari terbaik
  hasil_tuning_terbaik.json  konfigurasi terbaik; dibaca eksperimen.py untuk metode ga_tuned
"""
import argparse
import csv
import json
import os
import random
import statistics
import time
from concurrent.futures import ProcessPoolExecutor

from ga.algoritma import GAConfig, run_ga
from ga.data import cari_destinasi, load_dataset
from ga.fitness import nilai_minat
from ga.kapasitas import TripInput, build_problem

ANGGARAN_DEKODE = 20_000
BENIH_TUNING = range(101, 106)
POPULASI = [20, 30, 40, 50, 60, 80, 100, 120, 150, 200]
BAWAAN = dict(populasi=100, pc=0.8, pm=0.05, elit=2, turnamen=3, variasi=0.7)


def skenario_tuning(ds):
    """Tiga skenario yang berbeda dari skenario evaluasi: lokasi awal, minat, moda, dan lama perjalanan."""
    cari = lambda nama: cari_destinasi(ds, nama).index  # noqa: E731
    return {
        "kotatua-2hari": TripInput(budget=800_000, days=2, start=cari("Jakarta History Museum"),
                                   tag_weights={"art-and-culture": 1, "history": 0.6}),
        "tmii-1hari": TripInput(budget=600_000, days=1, start=cari("Taman Mini Indonesia Indah"), mode="mobil",
                                children=2, tag_weights={"kids-friendly": 1, "museum": 0.5}),
        "ancol-3hari": TripInput(budget=1_200_000, days=3, start=cari("Taman Impian Jaya Ancol"), mode="motor",
                                 tag_weights={"outdoors": 1, "beach": 0.8, "amusement-park": 0.5}),
    }


def acak_konfigurasi(n, seed=2026):
    """Konfigurasi ke-0 adalah nilai bawaan (pembanding); sisanya diacak dari ruang pencarian."""
    rng = random.Random(seed)
    hasil = [dict(id=0, **BAWAAN)]
    while len(hasil) < n:
        pop = rng.choice(POPULASI)
        k = dict(
            id=len(hasil),
            populasi=pop,
            pc=round(rng.uniform(0.5, 1.0), 2),
            pm=round(rng.uniform(0.01, 0.2), 3),
            elit=rng.randint(0, min(5, pop - 1)),
            turnamen=rng.randint(2, 7),
            variasi=round(rng.uniform(0.5, 0.9), 2),
        )
        if all({a: b for a, b in k.items() if a != "id"} != {a: b for a, b in h.items() if a != "id"} for h in hasil):
            hasil.append(k)
    return hasil


def ke_ga(k, seed):
    return GAConfig(pop_size=k["populasi"], generations=ANGGARAN_DEKODE // k["populasi"],
                    crossover_rate=k["pc"], mutation_rate=k["pm"], elite=k["elit"],
                    tournament_k=k["turnamen"], seed=seed, faktor_variasi=k["variasi"])


# ---- pekerja (satu proses per inti CPU) --------------------------------------------------------------

_MASALAH = {}


def _siapkan():
    ds = load_dataset()
    _MASALAH.update({nama: build_problem(ds, trip) for nama, trip in skenario_tuning(ds).items()})


def _jalan(tugas):
    k, nama, seed = tugas
    problem = _MASALAH[nama]
    t = time.perf_counter()
    plan = run_ga(problem, ke_ga(k, seed)).plan
    nodes = [v.node for d in plan.days for v in d.visits]
    return dict(konfigurasi=k["id"], skenario=nama, benih=seed,
                V=round(nilai_minat(problem, nodes), 6),  # faktor acuan 0,7 (bawaan Problem)
                W=plan.W, U=plan.U, J=plan.distance_m, B=plan.cost, n=plan.n_places,
                detik=round(time.perf_counter() - t, 3))


# ---- ringkasan ----------------------------------------------------------------------------------------


def ringkas(konfigurasi, baris):
    """
    Median dihitung per skenario lebih dulu, lalu dirata-rata. Median gabungan 15 jalan tidak dipakai karena
    skala V tiap skenario berbeda: median gabungan hampir selalu jatuh di skenario tengah sehingga banyak seri.
    """
    skenario = sorted({r["skenario"] for r in baris})
    hasil = []
    for k in konfigurasi:
        per = {s: sorted(r["V"] for r in baris if r["konfigurasi"] == k["id"] and r["skenario"] == s) for s in skenario}
        median = {s: statistics.median(v) for s, v in per.items()}
        iqr = [statistics.quantiles(v, n=4, method="inclusive") for v in per.values()]
        semua = [x for v in per.values() for x in v]
        hasil.append(dict(k, generasi=ANGGARAN_DEKODE // k["populasi"],
                          median_V=round(statistics.fmean(median.values()), 4),
                          **{f"median_{s}": round(m, 4) for s, m in median.items()},
                          IQR_V=round(statistics.fmean(q[2] - q[0] for q in iqr), 4),
                          rata_V=round(statistics.fmean(semua), 4), jalan=len(semua)))
    hasil.sort(key=lambda r: (-r["median_V"], -r["rata_V"], r["IQR_V"]))
    for peringkat, r in enumerate(hasil, 1):
        r["peringkat"] = peringkat
    return hasil


def tulis_csv(path, baris):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(baris[0]))
        w.writeheader()
        w.writerows(baris)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--konfigurasi", type=int, default=60, help="jumlah konfigurasi (termasuk bawaan)")
    ap.add_argument("--jobs", type=int, default=os.cpu_count(), help="jumlah proses paralel")
    ap.add_argument("--seed", type=int, default=2026, help="benih pengacak konfigurasi")
    ap.add_argument("--out", default="hasil_tuning")
    ap.add_argument("--ringkas-saja", action="store_true",
                    help="tidak menjalankan GA; meringkas ulang <out>.csv dari jalan sebelumnya")
    a = ap.parse_args()

    konfigurasi = acak_konfigurasi(a.konfigurasi, a.seed)
    nama_skenario = list(skenario_tuning(load_dataset()))
    mulai = time.perf_counter()
    if a.ringkas_saja:
        with open(f"{a.out}.csv", encoding="utf-8") as f:
            baris = [dict(r, konfigurasi=int(r["konfigurasi"]), V=float(r["V"])) for r in csv.DictReader(f)]
        print(f"Meringkas ulang {len(baris)} jalan dari {a.out}.csv")
    else:
        tugas = [(k, nama, s) for k in konfigurasi for nama in nama_skenario for s in BENIH_TUNING]
        print(f"{len(konfigurasi)} konfigurasi x {len(nama_skenario)} skenario x {len(BENIH_TUNING)} benih "
              f"= {len(tugas)} jalan, {a.jobs} proses")
        baris = []
        with ProcessPoolExecutor(max_workers=a.jobs, initializer=_siapkan) as ex:
            for i, r in enumerate(ex.map(_jalan, tugas, chunksize=4), 1):
                baris.append(r)
                if i % 50 == 0 or i == len(tugas):
                    print(f"  {i}/{len(tugas)} jalan selesai ({time.perf_counter() - mulai:.0f} detik)", flush=True)
        tulis_csv(f"{a.out}.csv", baris)

    hasil = ringkas(konfigurasi, baris)
    tulis_csv(f"{a.out}_ringkas.csv", hasil)
    terbaik = hasil[0]
    bawaan = next(r for r in hasil if r["id"] == 0)
    with open(f"{a.out}_terbaik.json", "w", encoding="utf-8") as f:
        json.dump({k: terbaik[k] for k in ("id", "populasi", "generasi", "pc", "pm", "elit", "turnamen",
                                            "variasi", "median_V", "IQR_V", "rata_V")}, f, indent=2)

    print(f"\n10 konfigurasi terbaik (rata-rata median V per skenario, faktor acuan 0,7, "
          f"{len(nama_skenario)} skenario x {len(BENIH_TUNING)} benih):")
    print(f"  {'#':>2} {'id':>3} {'pop':>4} {'gen':>5} {'pc':>5} {'pm':>6} {'elit':>4} {'turn':>4} {'var':>5} "
          f"{'median V':>9} {'IQR':>7} {'rata':>7}")
    for r in hasil[:10]:
        print(f"  {r['peringkat']:>2} {r['id']:>3} {r['populasi']:>4} {r['generasi']:>5} {r['pc']:>5} {r['pm']:>6} "
              f"{r['elit']:>4} {r['turnamen']:>4} {r['variasi']:>5} {r['median_V']:>9.4f} {r['IQR_V']:>7.4f} "
              f"{r['rata_V']:>7.4f}")
    print(f"\nKonfigurasi bawaan (id 0) di peringkat {bawaan['peringkat']} dengan median V {bawaan['median_V']:.4f}.")
    print(f"Disimpan: {a.out}.csv, {a.out}_ringkas.csv, {a.out}_terbaik.json "
          f"({time.perf_counter() - mulai:.0f} detik)")


if __name__ == "__main__":
    main()
