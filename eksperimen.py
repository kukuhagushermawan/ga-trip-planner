"""
EVALUASI 

Untuk tiap skenario dan tiap metode: 30 jalan independen dengan benih 1..30. Dicatat per jalan
W, U, V, J, B, jumlah destinasi, waktu komputasi, dan generasi saat fitness terbaik tercapai.
Dilaporkan median dan rentang antarkuartil (IQR), uji Wilcoxon berpasangan (GA vs tiap pembanding,
pada V per skenario), dan uji Friedman (semua metode pada banyak skenario). Hanya pustaka standar.

  python eksperimen.py                      # semua skenario, 30 benih (lama: puluhan menit)
  python eksperimen.py --runs 3 --gens 30   # cepat, untuk mencoba
  python eksperimen.py --variasi 0.5,0.7,0.9 --scenario longgar-3hari   # analisis sensitivitas
  python eksperimen.py --optimum            # acuan optimum: 15 destinasi terdekat Monas, 2 hari

Metode "ga_tanpa_ls" diambil dari run GA yang sama sebelum pencarian lokal (benih sama, sehingga
identik dengan menjalankan GA dengan local_search=False). Pembanding acak memakai jumlah dekode
yang sama dengan GA (pop x gens = 20.000). Rakus deterministik, jadi satu jalan cukup dan diulang nilainya.

Metode "ga_tuned" memakai konfigurasi terbaik dari tuning.py (hasil_tuning_terbaik.json) dengan anggaran
dekode yang sama: generasi = 20.000 / populasi. V-nya dinilai dengan faktor variasi yang sama dengan metode
lain, lalu dibandingkan dengan GA bawaan lewat uji Wilcoxon berpasangan.
"""
import argparse
import csv
import json
import os
import math
import statistics
import time
from dataclasses import replace

from ga.algoritma import GAConfig, run_ga
from ga.data import cari_destinasi, load_dataset
from ga.kapasitas import TripInput, build_problem
from ga.data import DIKECUALIKAN
from ga.fitness import nilai_minat
from ga.pembanding import dataset_bagian, decoder_only, greedy, optimum_kecil, random_search

MINAT = {"museum": 1, "history": 0.5}


def skenario(ds):
    s = cari_destinasi(ds, "National Monument").index
    must = (cari_destinasi(ds, "Jakarta History Museum").index, cari_destinasi(ds, "Ragunan Zoo").index)
    base = dict(start=s, tag_weights=MINAT)
    return {
        "longgar-1hari": TripInput(budget=1_000_000, days=1, **base),
        "longgar-3hari": TripInput(budget=1_500_000, days=3, **base),
        "ketat-3hari": TripInput(budget=250_000, days=3, **base),
        "wajib-3hari": TripInput(budget=1_500_000, days=3, mandatory=must, **base),
        "mobil-3hari": TripInput(budget=1_500_000, days=3, mode="mobil", adults=3, children=2, **base),
        "motor-3hari": TripInput(budget=1_500_000, days=3, mode="motor", adults=1, **base),
        "jam-beda-3hari": TripInput(budget=1_500_000, days=3, hours=[(480, 960), (600, 1200), (540, 1020)],
                                    start_day=5, **base),
    }


def baris(plan, detik, gen=None):
    return dict(W=plan.W, U=plan.U, V=plan.V, J=plan.distance_m, B=plan.cost, n=plan.n_places,
                detik=round(detik, 3), gen_terbaik=gen)


def v_ulang(problem, plan):
    """V rencana dinilai dengan faktor variasi milik problem (dipakai untuk ga_tuned yang faktornya lain)."""
    return round(nilai_minat(problem, [v.node for d in plan.days for v in d.visits]), 9)


def jalankan(problem, seed, gens, pop, tuned=None):
    out = {}
    t = time.perf_counter()
    r = run_ga(problem, GAConfig(pop_size=pop, generations=gens, seed=seed))
    out["ga"] = baris(r.plan, time.perf_counter() - t, r.best_generation)
    out["ga_tanpa_ls"] = baris(r.plan_before_ls, r.seconds, r.best_generation)
    t = time.perf_counter()
    _, p = random_search(problem, evaluations=pop * gens, seed=seed)
    out["acak"] = baris(p, time.perf_counter() - t)
    t = time.perf_counter()
    _, p = decoder_only(problem, pop_size=pop, seed=seed)
    out["dekoder"] = baris(p, time.perf_counter() - t)
    if tuned:
        t = time.perf_counter()
        cfg = GAConfig(pop_size=tuned["populasi"], generations=pop * gens // tuned["populasi"],
                       crossover_rate=tuned["pc"], mutation_rate=tuned["pm"], elite=tuned["elit"],
                       tournament_k=tuned["turnamen"], faktor_variasi=tuned["variasi"], seed=seed)
        r = run_ga(problem, cfg)
        out["ga_tuned"] = dict(baris(r.plan, time.perf_counter() - t, r.best_generation), V=v_ulang(problem, r.plan))
    return out


# ---- statistik (pustaka standar) -------------------------------------------------------------------


def median_iqr(xs):
    xs = sorted(xs)
    if len(xs) < 2:
        return xs[0], 0.0
    q = statistics.quantiles(xs, n=4, method="inclusive")
    return statistics.median(xs), q[2] - q[0]


def _ranks(values):
    order = sorted(range(len(values)), key=lambda i: values[i])
    r = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        for k in range(i, j + 1):
            r[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return r


def _norm_sf(z):
    return 0.5 * math.erfc(z / math.sqrt(2))


def wilcoxon(a, b):
    """Uji peringkat bertanda Wilcoxon dua sisi. Selisih 0 dibuang. Eksak untuk n <= 25 tanpa seri,
    selain itu pendekatan normal dengan koreksi seri dan koreksi kontinuitas. -> (W+, p, n)."""
    d = [x - y for x, y in zip(a, b) if x != y]
    n = len(d)
    if n == 0:
        return 0.0, 1.0, 0
    r = _ranks([abs(x) for x in d])
    w_plus = sum(ri for ri, x in zip(r, d) if x > 0)
    if n <= 25 and all(float(x).is_integer() for x in r):
        total = n * (n + 1) // 2
        cnt = [0] * (total + 1)
        cnt[0] = 1
        for k in range(1, n + 1):
            for s in range(total, k - 1, -1):
                cnt[s] += cnt[s - k]
        w = min(w_plus, total - w_plus)
        p = min(1.0, 2 * sum(cnt[: int(w) + 1]) / 2**n)
        return w_plus, p, n
    mean = n * (n + 1) / 4
    ties = {}
    for x in r:
        ties[x] = ties.get(x, 0) + 1
    var = n * (n + 1) * (2 * n + 1) / 24 - sum(t**3 - t for t in ties.values()) / 48
    if var <= 0:
        return w_plus, 1.0, n
    z = (abs(w_plus - mean) - 0.5) / math.sqrt(var)
    return w_plus, min(1.0, 2 * _norm_sf(max(z, 0))), n


def _chi2_sf(x, k):
    """P(X > x) untuk chi-kuadrat derajat bebas k (fungsi gamma tak lengkap teregulasi)."""
    if x <= 0:
        return 1.0
    a, x2 = k / 2, x / 2
    if x2 < a + 1:  # deret
        term = s = 1 / a
        n = a
        for _ in range(500):
            n += 1
            term *= x2 / n
            s += term
        return max(0.0, 1 - s * math.exp(-x2 + a * math.log(x2) - math.lgamma(a)))
    b, c, dd = x2 + 1 - a, 1e300, 1 / (x2 + 1 - a)  # pecahan berlanjut
    h = dd
    for i in range(1, 500):
        an = -i * (i - a)
        b += 2
        dd = an * dd + b
        dd = 1 / (dd if abs(dd) > 1e-300 else 1e-300)
        c = b + an / c
        c = c if abs(c) > 1e-300 else 1e-300
        h *= dd * c
    return min(1.0, math.exp(-x2 + a * math.log(x2) - math.lgamma(a)) * h)


def friedman(blocks):
    """blocks: daftar baris, tiap baris = nilai semua metode pada satu skenario (lebih besar = lebih baik).
    -> (statistik chi-kuadrat dengan koreksi seri, p, rata-rata peringkat per metode)."""
    n, k = len(blocks), len(blocks[0])
    ranks = [_ranks(row) for row in blocks]
    R = [sum(r[j] for r in ranks) for j in range(k)]
    stat = 12 / (n * k * (k + 1)) * sum(x * x for x in R) - 3 * n * (k + 1)
    tie = 0
    for row in blocks:
        cnt = {}
        for v in row:
            cnt[v] = cnt.get(v, 0) + 1
        tie += sum(t**3 - t for t in cnt.values())
    denom = 1 - tie / (n * k * (k * k - 1))
    stat = stat / denom if denom > 0 else 0.0
    return stat, _chi2_sf(stat, k - 1), [x / n for x in R]


# ---- acuan optimum pada instans kecil ---------------------------------------------------------------


def instans_kecil(ds, n=15):
    """n destinasi dengan waktu tempuh terpendek dari Monas (titik awal), 2 hari, tanpa wajib, minimum 0."""
    s = cari_destinasi(ds, "National Monument").index
    dekat = sorted((d.index for d in ds.destinasi if d.name not in DIKECUALIKAN and d.index != s),
                   key=lambda i: (ds.duration_s[s][i] if ds.duration_s[s][i] >= 0 else 10**9, i))[:n]
    bagian = dataset_bagian(ds, dekat + [s])
    awal = next(d.index for d in bagian.destinasi if d.name == "National Monument")
    trip = TripInput(budget=1_500_000, days=2, start=awal, tag_weights=dict(MINAT, **{"art-and-culture": 0.5}),
                     min_per_day=0)
    return build_problem(bagian, trip)


def acuan_optimum(runs, gens, pop, n):
    """Selisih (V optimum - V GA) / V optimum untuk `runs` benih. Hanya berlaku untuk instans kecil."""
    problem = instans_kecil(load_dataset(), n)
    t = time.perf_counter()
    opt, tuntas = optimum_kecil(problem)
    print(f"Instans kecil: {problem.n} kandidat, 2 hari, M_d = {problem.M}")
    print(f"V optimum = {opt.V:.4f} ({'tuntas' if tuntas else 'BATAS WAKTU HABIS, belum pasti optimum'}, "
          f"{time.perf_counter() - t:.1f} detik)")
    selisih = []
    for seed in range(1, runs + 1):
        v = run_ga(problem, GAConfig(pop_size=pop, generations=gens, seed=seed)).plan.V
        selisih.append((opt.V - v) / opt.V if opt.V else 0.0)
    med, iqr = median_iqr(selisih)
    kena = sum(1 for x in selisih if x <= 1e-9)
    print(f"Selisih GA terhadap optimum: median {med:.2%}, IQR {iqr:.2%}, terburuk {max(selisih):.2%}; "
          f"{kena} dari {runs} benih mencapai optimum")


# ---- utama ------------------------------------------------------------------------------------------


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--runs", type=int, default=30)
    ap.add_argument("--gens", type=int, default=200)
    ap.add_argument("--pop", type=int, default=100)
    ap.add_argument("--scenario", action="append", help="nama skenario (boleh diulang); kosong = semua")
    ap.add_argument("--variasi", default="0.7", help="faktor variasi, mis. 0.5,0.7,0.9")
    ap.add_argument("--out", default="hasil_eksperimen.csv")
    ap.add_argument("--optimum", action="store_true", help="hanya jalankan acuan optimum pada instans kecil")
    ap.add_argument("--n-kecil", type=int, default=15, help="jumlah destinasi instans kecil")
    ap.add_argument("--tuned", default="hasil_tuning_terbaik.json", help="konfigurasi terbaik dari tuning.py")
    a = ap.parse_args()
    if a.optimum:
        return acuan_optimum(a.runs, a.gens, a.pop, a.n_kecil)

    ds = load_dataset()
    semua = skenario(ds)
    pilih = a.scenario or list(semua)
    metode = ["ga", "ga_tanpa_ls", "acak", "rakus", "dekoder"]
    tuned = None
    if os.path.exists(a.tuned):
        with open(a.tuned, encoding="utf-8") as f:
            tuned = json.load(f)
        metode.append("ga_tuned")
        print(f"ga_tuned: populasi {tuned['populasi']}, pc {tuned['pc']}, pm {tuned['pm']}, elit {tuned['elit']}, "
              f"turnamen {tuned['turnamen']}, variasi {tuned['variasi']}")
    else:
        print(f"{a.tuned} belum ada; jalankan python tuning.py dulu untuk menambah metode ga_tuned.")
    rows, ringkas = [], {}
    for fv in [float(x) for x in a.variasi.split(",")]:
        for nama in pilih:
            problem = replace(build_problem(ds, semua[nama]), faktor_variasi=fv)
            t = time.perf_counter()
            _, gp = greedy(problem)
            rakus = baris(gp, time.perf_counter() - t)
            for seed in range(1, a.runs + 1):
                hasil = jalankan(problem, seed, a.gens, a.pop, tuned)
                hasil["rakus"] = rakus
                for m in metode:
                    rows.append(dict(variasi=fv, skenario=nama, metode=m, benih=seed, **hasil[m]))
                print(f"variasi {fv} | {nama} | benih {seed}: V ga {hasil['ga']['V']:.3f}, "
                      f"acak {hasil['acak']['V']:.3f}, rakus {rakus['V']:.3f}")
            ringkas[(fv, nama)] = {m: [r for r in rows if r["variasi"] == fv and r["skenario"] == nama
                                       and r["metode"] == m] for m in metode}

    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"\nData per jalan disimpan di {a.out}")

    print("\nMEDIAN [IQR] per skenario")
    for (fv, nama), per in ringkas.items():
        print(f"\n{nama} (variasi {fv})")
        print(f"  {'metode':12s} {'V':>16s} {'J (km)':>16s} {'B (Rp)':>20s} {'W':>4s} {'U':>4s} {'detik':>8s}")
        for m in metode:
            cell = lambda key, sk=1: "%.3f [%.3f]" % tuple(v / sk for v in median_iqr([r[key] for r in per[m]]))
            print(f"  {m:12s} {cell('V'):>16s} {cell('J', 1000):>16s} {cell('B'):>20s} "
                  f"{statistics.median(r['W'] for r in per[m]):>4g} {statistics.median(r['U'] for r in per[m]):>4g} "
                  f"{statistics.median(r['detik'] for r in per[m]):>8.2f}")
        for m in metode[1:]:
            wp, p, n = wilcoxon([r["V"] for r in per["ga"]], [r["V"] for r in per[m]])
            print(f"  Wilcoxon GA vs {m:12s}: W+ = {wp:g}, n = {n}, p = {p:.4g}")
        if tuned:
            md = statistics.median(r["V"] for r in per["ga"])
            mt = statistics.median(r["V"] for r in per["ga_tuned"])
            wp, p, n = wilcoxon([r["V"] for r in per["ga_tuned"]], [r["V"] for r in per["ga"]])
            arah = "tuned lebih baik" if mt > md else "bawaan lebih baik" if mt < md else "sama"
            print(f"  Default vs tuned: median V {md:.3f} vs {mt:.3f} ({arah}), W+ = {wp:g}, n = {n}, p = {p:.4g}"
                  + (" (signifikan)" if p < 0.05 else " (tidak signifikan)"))

    if len(ringkas) >= 2:
        blocks = [[statistics.median(r["V"] for r in per[m]) for m in metode] for per in ringkas.values()]
        stat, p, mean_rank = friedman(blocks)
        print(f"\nFriedman ({len(blocks)} skenario, {len(metode)} metode, median V): chi2 = {stat:.3f}, p = {p:.4g}")
        for m, rr in zip(metode, mean_rank):
            print(f"  rata-rata peringkat {m:12s}: {rr:.2f} (lebih besar = lebih baik)")
        if p < 0.05:
            print("  signifikan: lanjutkan dengan uji Wilcoxon berpasangan di atas (koreksi Holm disarankan)")


if __name__ == "__main__":
    main()
