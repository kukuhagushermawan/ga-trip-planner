"""
PEMBANDING (BASELINE) - semua memakai dekoder, tabel, dan data yang sama dengan GA,
dengan jumlah evaluasi yang sama (100 x 200 = 20.000 dekode).

  acak                 20.000 kromosom acak dari pembangkit populasi awal, ambil yang terbaik
  rakus (greedy)       per hari, tambahkan kandidat dengan rasio minat_i / (t(posisi, i) + durasi_i)
                       tertinggi (minat langsung, tanpa faktor variasi) yang masih muat menurut dekoder
  dekoder              populasi awal GA saja (100 kromosom), tanpa evolusi dan tanpa pencarian lokal
  GA tanpa pencarian lokal  -> run_ga(..., GAConfig(local_search=False)) atau GAResult.plan_before_ls

ACUAN OPTIMUM PADA INSTANS KECIL (sekitar 15 destinasi, 2 hari)
  optimum_kecil        penelusuran lengkap dengan pemangkasan (branch and bound) untuk nilai V terbesar,
                       memakai aturan kelayakan yang sama persis dengan dekoder. Dipakai untuk melaporkan
                       selisih (V optimum - V GA) / V optimum. Hasilnya hanya berlaku untuk instans kecil.
  dataset_bagian       potongan dataset (titik awal + beberapa destinasi) untuk membangun instans kecil
"""
import random
import time
from dataclasses import replace

from .data import Dataset
from .fitness import decode, nilai_minat
from .kromosom import empty_chromosome, gene, locked_slots, random_chromosome


def random_search(problem, evaluations=20_000, seed=42):
    rng = random.Random(seed)
    best, best_plan = None, None
    for _ in range(evaluations):
        chrom = random_chromosome(problem, rng)
        plan = decode(problem, chrom)
        if best_plan is None or plan.fitness > best_plan.fitness:
            best, best_plan = chrom, plan
    return best, best_plan


def decoder_only(problem, pop_size=100, seed=42):
    """Sama dengan populasi awal run_ga dengan benih yang sama."""
    return random_search(problem, evaluations=pop_size, seed=seed)


def greedy(problem):
    """Deterministik. Destinasi wajib dan terkunci didahulukan supaya kriteria W tidak dikorbankan;
    seri rasio diputus menurut ID dataset (urutan indeks lokal)."""
    chrom = empty_chromosome(problem)
    for d in range(problem.D):
        filled = locked_slots(problem, d)
        while filled < problem.M[d]:
            plan = decode(problem, chrom)
            visits = plan.days[d].visits
            pos = visits[-1].node if visits else problem.S
            pakai = {g for row in chrom for g in row if g}
            calon = []
            for i in problem.C[d]:
                if gene(i) in pakai or problem.t[pos][i] is None:
                    continue
                rasio = problem.interest[i] / (problem.t[pos][i] + problem.dur[i] or 1)
                calon.append((i not in problem.mandatory, -rasio, i))
            calon.sort()
            dipilih = None
            for _, _, i in calon:
                chrom[d][filled] = gene(i)
                if any(v.node == i for v in decode(problem, chrom).days[d].visits):
                    dipilih = i
                    break
                chrom[d][filled] = 0
            if dipilih is None:
                break
            filled += 1
    # buang slot yang dilewati dekoder supaya kromosom = rencana
    plan = decode(problem, chrom)
    for d in range(problem.D):
        ok = [gene(v.node) for v in plan.days[d].visits]
        chrom[d] = ok + [0] * (problem.M[d] - len(ok))
    return chrom, decode(problem, chrom)


# ---- Acuan optimum pada instans kecil ---------------------------------------------------------------


def dataset_bagian(dataset, indeks):
    """Dataset berisi destinasi `indeks` saja (urutan dipertahankan, matriks ikut dipotong)."""
    indeks = sorted(set(indeks))
    dest = [dataset.destinasi[i] for i in indeks]
    baru = [replace(d, index=k) for k, d in enumerate(dest)]

    def potong(m):
        return [[m[a][b] for b in indeks] for a in indeks]

    return Dataset(baru, potong(dataset.distance_m), potong(dataset.duration_s))


def _batas_atas_tambahan(problem, dipakai, sisa_kandidat, sisa_slot):
    """
    Batas atas kenaikan V jika paling banyak `sisa_slot` tempat dari `sisa_kandidat` ditambahkan,
    tanpa memeriksa kelayakan (jadi selalu >= kenaikan sebenarnya). Per kelompok tag utama, k tempat
    terbaik adalah k tempat bermintat tertinggi; kelompok digabung dengan pemrograman dinamis.
    """
    per_tag = {}
    for i in sisa_kandidat:
        if problem.interest[i] > 0:
            per_tag.setdefault(problem.main_tag[i], []).append(i)
    terbaik = [0.0] * (sisa_slot + 1)  # terbaik[k] = kenaikan terbesar dengan k tempat
    for tag, calon in per_tag.items():
        calon.sort(key=lambda i: (-problem.interest[i], problem.nodes[i]))
        ada = [i for i in dipakai if problem.main_tag[i] == tag]
        dasar = nilai_minat(problem, ada)
        naik = [0.0] + [nilai_minat(problem, ada + calon[:k]) - dasar for k in range(1, min(len(calon), sisa_slot) + 1)]
        gabung = terbaik[:]
        for total in range(sisa_slot + 1):
            for k in range(1, min(len(naik) - 1, total) + 1):
                gabung[total] = max(gabung[total], terbaik[total - k] + naik[k])
        terbaik = gabung
    return max(terbaik)


def optimum_kecil(problem, batas_detik=600):
    """
    Nilai V terbesar yang bisa dicapai rencana layak mana pun, dengan penelusuran lengkap.
    Aturan kelayakan = dekoder: tempat ditambahkan di akhir rute hari itu, jam buka dihormati, harus
    sempat pulang sebelum jam selesai, dan biaya kumulatif (sudah termasuk ongkos pulang) <= anggaran.
    Pemangkasan:
      - batas atas V (_batas_atas_tambahan) tidak melebihi V terbaik yang sudah ditemukan
      - dominasi: keadaan (hari, himpunan dipakai, posisi) dengan jam dan biaya tidak lebih kecil
    Hanya dipakai pada instans tanpa destinasi wajib dan dengan minimum per hari 0, sehingga
    kriteria W dan U selalu 0 dan urutan fitness ditentukan oleh V lebih dulu.
    -> (rencana optimum hasil dekoder, selesai_tuntas). selesai_tuntas False jika batas waktu habis.
    """
    p = problem
    if p.mandatory or any(p.min_d):
        raise ValueError("optimum_kecil hanya untuk instans tanpa destinasi wajib dan minimum per hari 0")
    S, budget = p.S, p.trip.budget
    mulai_jam = time.perf_counter()
    terbaik = {"V": -1.0, "rute": None}
    catatan = {}
    tuntas = True

    def didominasi(kunci, jam, biaya):
        daftar = catatan.setdefault(kunci, [])
        if any(j <= jam and b <= biaya for j, b in daftar):
            return True
        daftar[:] = [(j, b) for j, b in daftar if not (jam <= j and biaya <= b)] + [(jam, biaya)]
        return False

    def telusur(d, posisi, jam, biaya, rute, dipakai):
        nonlocal tuntas
        if time.perf_counter() - mulai_jam > batas_detik:
            tuntas = False
            return
        V = nilai_minat(p, dipakai)
        if V > terbaik["V"] + 1e-12:
            terbaik["V"], terbaik["rute"] = V, [r[:] for r in rute]
        if d >= p.D:
            return
        pakai = set(dipakai)
        sisa = {i for e in range(d, p.D) for i in p.C[e] if i not in pakai}
        slot = max(0, p.M[d] - len(rute[d])) + sum(p.M[d + 1:])
        if V + _batas_atas_tambahan(p, dipakai, sisa, slot) <= terbaik["V"] + 1e-12:
            return
        if didominasi((d, frozenset(pakai), posisi), jam, biaya):
            return
        calon = sorted((i for i in p.C[d] if i not in pakai and p.interest[i] > 0),
                       key=lambda i: (-p.interest[i], p.nodes[i]))
        for x in calon:
            if len(rute[d]) >= p.M[d]:
                break
            tempuh, pulang = p.t[posisi][x], p.t[x][S]
            if tempuh is None or pulang is None or p.c[posisi][x] is None or p.c[x][S] is None:
                continue
            buka, tutup = p.window[d][x]
            selesai = max(jam + tempuh, buka) + p.dur[x]
            if selesai > tutup or selesai + pulang > p.hours[d][1]:
                continue
            biaya_baru = biaya - p.c[posisi][S] + p.c[posisi][x] + p.k[x] + p.c[x][S]
            if biaya_baru > budget:
                continue
            rute[d].append(x)
            telusur(d, x, selesai, biaya_baru, rute, dipakai + [x])
            rute[d].pop()
        if d + 1 < p.D:  # tutup hari ini, lanjut ke hari berikutnya dari titik awal
            telusur(d + 1, S, p.hours[d + 1][0], biaya, rute, dipakai)

    telusur(0, S, p.hours[0][0], 0, [[] for _ in range(p.D)], [])
    rute = terbaik["rute"] or [[] for _ in range(p.D)]
    chrom = [[gene(i) for i in rute[d]] + [0] * (p.M[d] - len(rute[d])) for d in range(p.D)]
    return decode(p, chrom), tuntas
