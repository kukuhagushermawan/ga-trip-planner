"""
LANGKAH 1-5 - SEBELUM GA
  1. Validasi format input
  2. Pra-cek kelayakan 1-3 (titik awal, wajib vs hindari, tiket wajib)
  3. Saring kandidat per hari (C_d) + skor minat; pra-cek 4-5
  4. Tabel waktu t(i,j), biaya ruas c(i,j), biaya kunjungan k(i) menurut moda
  5. Kapasitas M_d (batas atas sah jumlah tempat per hari) dan minimum min_d; pra-cek 6-8

Hasilnya objek Problem yang dibaca GA dan dekoder. Semua waktu dalam menit bulat (dibulatkan ke atas),
semua uang dalam rupiah bulat (dibulatkan ke atas sekali di akhir), jarak dalam meter.
"""
import math
from dataclasses import dataclass, field

from .data import DIKECUALIKAN
from .konfigurasi import BATAS_TEKNIS_SLOT, FAKTOR_VARIASI, HARI, MODA


@dataclass
class TripInput:
    budget: int = 1_000_000
    days: int = 5
    start_day: int = 1  # hari kalender hari pertama: 0 = Minggu, 1 = Senin, ... 6 = Sabtu
    hours: list = None  # [(mulai, selesai)] menit sejak 00.00 per hari; None -> 09.00-17.00 setiap hari
    adults: int = 2
    children: int = 0
    start: int = None  # indeks dataset titik awal (wajib diisi)
    visit_start: bool = False  # opsi "kunjungi titik awal"
    mode: str = "taksi"  # taksi | mobil | motor
    tag_weights: dict = field(default_factory=dict)
    mandatory: tuple = ()  # indeks dataset destinasi wajib
    avoid: tuple = ()  # indeks dataset destinasi yang dihindari
    min_per_day: int = None
    max_per_day: int = None
    locked: tuple = ()  # simpan sebagian: ((indeks dataset, hari 1..D), ...) urutan = urutan kunjungan

    def jam(self):
        return list(self.hours) if self.hours is not None else [(9 * 60, 17 * 60)] * self.days


def lama_teks(menit):
    """150 -> '2 jam 30 menit'."""
    j, m = divmod(int(menit), 60)
    return " ".join(x for x in (f"{j} jam" if j else "", f"{m} menit" if m or not j else "") if x)


def rp(x):
    """Rupiah dengan pemisah ribuan titik: 1500000 -> Rp1.500.000."""
    return "Rp" + f"{round(x):,}".replace(",", ".")


class PrecheckError(ValueError):
    def __init__(self, nomor, alasan, saran):
        self.nomor, self.alasan, self.saran = nomor, alasan, saran
        super().__init__(f"Pra-cek {nomor} gagal: {alasan}. Saran: {saran}")


@dataclass
class Problem:
    trip: TripInput
    dataset: object
    moda: object
    vehicles: int
    D: int
    hours: list  # [(mulai_d, akhir_d)]
    T: list  # T_d menit
    cal_day: list  # hari kalender tiap hari (0 = Minggu)
    nodes: list  # nodes[i] = indeks dataset kandidat lokal i; titik awal = node ke-n (S)
    S: int  # indeks titik awal di tabel (= n)
    C: list  # C[d] = himpunan indeks lokal kandidat hari d (d mulai 0)
    dur: list  # durasi kunjungan (menit) per kandidat lokal
    interest: list  # minat_i 0..1
    main_tag: list  # tag utama atau None
    t: list  # (n+1)x(n+1) menit, None = tidak terjangkau
    dist: list  # (n+1)x(n+1) meter
    c: list  # (n+1)x(n+1) Rp
    k: list  # biaya kunjungan per kandidat lokal (tiket + parkir)
    window: list  # window[d][i] = (buka, tutup) menit
    M: list  # slot maksimum per hari
    min_d: list
    mandatory: frozenset  # indeks lokal
    locked: dict  # hari (0-based) -> list indeks lokal berurutan
    weights: dict  # bobot minat yang dipakai (sesudah aturan "kosong = semua 1")
    weights_default: bool
    skipped_days: list = field(default_factory=list)
    tech_cut_days: list = field(default_factory=list)
    removed: dict = field(default_factory=dict)  # indeks dataset -> alasan dibuang (semua hari)
    faktor_variasi: float = FAKTOR_VARIASI  # f_i = faktor^(peringkat - 1) dalam kelompok tag utama

    @property
    def n(self):
        return len(self.nodes)

    def dest(self, i):
        """Objek Destinasi untuk indeks lokal i (atau S untuk titik awal)."""
        idx = self.trip.start if i == self.S else self.nodes[i]
        return self.dataset.destinasi[idx]

    def local(self, dataset_index):
        return self.nodes.index(dataset_index)


# ---- Langkah 1: validasi ---------------------------------------------------------------------------


def validate_input(trip, dataset):
    e = []
    n = len(dataset.destinasi)
    if not trip.budget > 0:
        e.append("total anggaran harus lebih dari Rp0")
    if int(trip.days) != trip.days or trip.days < 1:
        e.append("jumlah hari minimal 1")
    if not 0 <= trip.start_day <= 6:
        e.append("hari pertama tidak dikenal")
    jam = trip.jam()
    if len(jam) != trip.days:
        e.append(f"jam untuk {trip.days} hari belum lengkap")
    for d, (a, b) in enumerate(jam, 1):
        if not 0 <= a < b <= 1440:
            e.append(f"jam selesai hari {d} harus lebih lambat dari jam mulai")
    if int(trip.adults) != trip.adults or trip.adults < 1:
        e.append("minimal ada 1 orang dewasa")
    if int(trip.children) != trip.children or trip.children < 0:
        e.append("jumlah anak tidak boleh minus")
    if trip.mode not in MODA:
        e.append("pilih kendaraan: taksi, mobil, atau motor")
    if any(w < 0 for w in trip.tag_weights.values()):
        e.append("nilai minat tidak boleh minus")
    if trip.start is None:
        e.append("lokasi awal belum dipilih")
    elif not 0 <= trip.start < n:
        e.append("lokasi awal tidak ditemukan")
    elif dataset.destinasi[trip.start].name in DIKECUALIKAN:
        e.append("lokasi awal ini tidak bisa dipakai karena koordinatnya di data tidak valid")
    for nama, daftar in (("wajib", trip.mandatory), ("yang dilewati", trip.avoid)):
        for i in daftar:
            if not 0 <= i < n:
                e.append(f"salah satu tempat {nama} tidak ditemukan")
            elif nama == "wajib" and dataset.destinasi[i].name in DIKECUALIKAN:
                e.append(f"{dataset.destinasi[i].nama} tidak bisa dipilih karena lokasinya di data tidak valid")
    for i, d in trip.locked:
        if not 1 <= d <= trip.days:
            e.append("ada tempat yang dikunci di luar jumlah hari")
    mn, mx = trip.min_per_day, trip.max_per_day
    if mn is not None and mn < 0:
        e.append("minimum tempat per hari tidak boleh minus")
    if mx is not None and mx < 0:
        e.append("maksimum tempat per hari tidak boleh minus")
    if mn is not None and mx is not None and mn > mx:
        e.append("minimum tempat per hari tidak boleh lebih besar dari maksimumnya")
    if e:
        raise ValueError("Masukan tidak valid: " + "; ".join(e))


# ---- Skor minat -------------------------------------------------------------------------------------


def bobot_efektif(tag_weights, dataset):
    """Bobot kosong atau semuanya 0 -> semua tag diberi bobot 1."""
    if not tag_weights or max(tag_weights.values()) <= 0:
        semua = sorted({t for d in dataset.destinasi for t in d.tags})
        return {t: 1.0 for t in semua}, True
    return dict(tag_weights), False


def preference_of(tags, weights):
    """Skor minat = bobot tertinggi di antara tag tempat / bobot tertinggi yang diisi pengguna (0..1)."""
    top = max([0, *weights.values()])
    if top <= 0:
        return 0.0
    return max([0, *(weights.get(t, 0) for t in tags)]) / top


def tag_utama(tags, weights):
    """Tag dengan bobot tertinggi milik tempat (seri: urutan alfabet); None jika minatnya 0."""
    kandidat = [t for t in tags if weights.get(t, 0) > 0]
    if not kandidat:
        return None
    return sorted(kandidat, key=lambda t: (-weights[t], t))[0]


# ---- Langkah 1-5: bangun Problem ---------------------------------------------------------------------


def _menit_tempuh(detik, faktor):
    if detik < 0:
        return None
    return math.ceil(detik * faktor / 60)


def build_problem(dataset, trip):
    validate_input(trip, dataset)
    D = trip.days
    jam = trip.jam()
    T = [b - a for a, b in jam]
    cal = [(trip.start_day + d) % 7 for d in range(D)]
    moda = MODA[trip.mode]
    orang = trip.adults + trip.children
    vehicles = math.ceil(orang / moda.kapasitas)
    s = trip.start
    dest = dataset.destinasi
    mandatory = list(dict.fromkeys(list(trip.mandatory) + [i for i, _ in trip.locked]))
    avoid = set(trip.avoid)

    # ---- Langkah 2: pra-cek 1-3
    if not trip.visit_start and s in mandatory:
        raise PrecheckError(1, f"{dest[s].nama} adalah lokasi awal, jadi belum dihitung sebagai destinasi",
                            "centang 'Sekalian kunjungi tempat ini' di bagian lokasi awal, "
                            "atau hapus dari daftar wajib dikunjungi")
    if trip.visit_start and s in avoid:
        raise PrecheckError(1, f"{dest[s].nama} ingin dikunjungi, tapi juga ada di daftar tempat yang dilewati",
                            "hapus dari daftar yang dilewati, atau hilangkan centang 'Sekalian kunjungi tempat ini'")
    both = [dest[i].nama for i in mandatory if i in avoid]
    if both:
        raise PrecheckError(2, f"{', '.join(both)} ada di daftar wajib sekaligus di daftar yang dilewati",
                            "pilih salah satu saja")

    def tiket(i):
        return dest[i].ticket * trip.adults + dest[i].tiket_anak * trip.children

    total_tiket = sum(tiket(i) for i in mandatory)
    if total_tiket > trip.budget:
        raise PrecheckError(3, f"tiket destinasi wajib saja sudah {rp(total_tiket)}, melebihi total anggaran",
                            f"tambah anggaran paling tidak {rp(total_tiket - trip.budget)}, "
                            "atau kurangi destinasi wajib dikunjungi")

    weights, weights_default = bobot_efektif(trip.tag_weights, dataset)

    # ---- tabel dasar terhadap indeks dataset (dipakai penyaringan sebelum indeks lokal dibuat)
    def t_ds(a, b):
        if a == b:
            return 0
        return _menit_tempuh(dataset.duration_s[a][b], moda.faktor_waktu)

    def c_ds(a, b):
        if a == b:
            return 0
        m = dataset.distance_m[a][b]
        return None if m < 0 else moda.biaya_ruas(m, vehicles)

    def k_ds(i):
        return tiket(i) + moda.parkir * vehicles

    def dur_ds(i):
        return math.ceil(round(dest[i].visit_hours * 60, 6))

    # ---- Langkah 3: saring kandidat per hari
    pool = [d.index for d in dest if d.name not in DIKECUALIKAN and (trip.visit_start or d.index != s)]
    reasons = {}  # indeks dataset -> [alasan per hari]
    C_ds = [set() for _ in range(D)]
    for i in pool:
        alasan = []
        for d in range(D):
            r = None
            if i in avoid:
                r = "kamu memilih untuk melewatinya"
            else:
                w = dest[i].jam_buka(cal[d])
                go, back = t_ds(s, i), t_ds(i, s)
                if w is None or w[1] - w[0] < dur_ds(i):
                    r = f"tempat ini tutup hari {HARI[cal[d]].capitalize()} atau jam bukanya terlalu singkat"
                elif go is None or back is None or c_ds(s, i) is None or c_ds(i, s) is None:
                    r = "tidak ada rute dari lokasi awal"
                elif go + dur_ds(i) + back > T[d]:
                    r = f"terlalu jauh: pergi, berkunjung, dan pulang butuh lebih dari {lama_teks(T[d])}"
                elif c_ds(s, i) + k_ds(i) + c_ds(i, s) > trip.budget:
                    r = "biaya ke sana saja sudah melebihi total anggaran"
            alasan.append(r)
            if r is None:
                C_ds[d].add(i)
        reasons[i] = alasan

    # Pra-cek 4: wajib lolos penyaringan
    for i in mandatory:
        if i not in reasons:
            raise PrecheckError(4, f"{dest[i].nama} adalah lokasi awal, jadi belum dihitung sebagai destinasi",
                                "centang 'Sekalian kunjungi tempat ini', atau hapus dari daftar wajib dikunjungi")
        if not any(i in C_ds[d] for d in range(D)):
            raise PrecheckError(4, f"{dest[i].nama} tidak bisa masuk rencana: {reasons[i][0]}",
                                "coba ubah hari, jam, atau anggaran, atau hapus dari daftar wajib dikunjungi")
    for i, d in trip.locked:
        if i not in C_ds[d - 1]:
            raise PrecheckError(4, f"{dest[i].nama} tidak bisa dikunci di hari {d}: {reasons[i][d - 1]}",
                                "kunci di hari lain, atau lepas kuncinya")

    nodes = sorted(set().union(*C_ds))
    # Pra-cek 5: ada kandidat
    if not nodes:
        raise PrecheckError(5, "tidak ada satu pun tempat yang bisa dikunjungi dengan pengaturan ini",
                            "tambah hari, perpanjang jam, tambah anggaran, atau kurangi tempat yang dilewati")
    removed = {i: next(r for r in reasons[i] if r) for i in pool if i not in set(nodes)}

    # ---- Langkah 4: tabel lokal (n kandidat + titik awal di indeks n)
    n = len(nodes)
    S = n
    allnodes = nodes + [s]
    t = [[t_ds(a, b) for b in allnodes] for a in allnodes]
    dist = [[0 if a == b else dataset.distance_m[a][b] for b in allnodes] for a in allnodes]
    c = [[c_ds(a, b) for b in allnodes] for a in allnodes]
    k = [k_ds(i) for i in nodes]
    dur = [dur_ds(i) for i in nodes]
    pos = {ds_i: li for li, ds_i in enumerate(nodes)}
    C = [{pos[i] for i in C_ds[d]} for d in range(D)]
    window = [[dest[i].jam_buka(cal[d]) or (0, 0) for i in nodes] for d in range(D)]
    interest = [preference_of(dest[i].tags, weights) for i in nodes]
    main_tag = [tag_utama(dest[i].tags, weights) for i in nodes]
    mand_local = frozenset(pos[i] for i in mandatory)
    locked = {}
    for i, d in trip.locked:
        locked.setdefault(d - 1, []).append(pos[i])

    # ---- Langkah 5: kapasitas
    M, min_d, skipped, tech_cut, m_per_day, r_per_day = [], [], [], [], [], []
    a_cost = []
    for i in range(n):
        masuk = [c[j][i] for j in range(n + 1) if j != i and c[j][i] is not None]
        a_cost.append(k[i] + min(masuk))
    pulang_rp = [c[i][S] for i in range(n) if c[i][S] is not None]
    L_rp = trip.budget - min(pulang_rp)
    K_budget = _prefix_count(sorted(a_cost), L_rp)
    for d in range(D):
        Cd = C[d]
        m_i = {}
        for i in Cd:
            masuk = [t[j][i] for j in list(Cd) + [S] if j != i and t[j][i] is not None]
            m_i[i] = min(masuk) if masuk else None
        Cd_ok = [i for i in Cd if m_i[i] is not None]
        back = [t[i][S] for i in Cd_ok if t[i][S] is not None]
        r = min(back) if back else None
        m_per_day.append(m_i)
        r_per_day.append(r)
        if not Cd_ok or r is None or T[d] <= r:
            M.append(0)
        else:
            w = sorted(dur[i] + m_i[i] for i in Cd_ok)
            M_time = _prefix_count(w, T[d] - r)
            batas = [M_time, K_budget, len(Cd_ok)]
            if trip.max_per_day is not None:
                batas.append(trip.max_per_day)
            tanpa_teknis = min(batas)
            Md = min(tanpa_teknis, BATAS_TEKNIS_SLOT)
            if BATAS_TEKNIS_SLOT < tanpa_teknis:
                tech_cut.append(d)
            M.append(Md)
        if M[d] == 0:
            skipped.append(d)
            min_d.append(0)
        elif trip.min_per_day is not None:
            if trip.min_per_day > M[d]:
                raise PrecheckError(8, f"hari ke-{d + 1} paling banyak cuma muat {M[d]} tempat, kurang dari "
                                    f"minimum {trip.min_per_day} tempat yang kamu minta",
                                    "turunkan minimum tempat per hari, atau kosongkan saja")
            min_d.append(trip.min_per_day)
        else:
            min_d.append(min(M[d], math.ceil(M[d] / 2)))

    # Pra-cek 6: waktu wajib cukup (batas bawah)
    if mand_local:
        butuh = 0
        for i in mand_local:
            vals = [m_per_day[d][i] for d in range(D) if i in m_per_day[d] and m_per_day[d][i] is not None]
            butuh += dur[i] + (min(vals) if vals else 0)
        rs = [r for r in r_per_day if r is not None]
        butuh += min(rs) if rs else 0
        if butuh > sum(T):
            raise PrecheckError(6, f"destinasi wajib butuh waktu paling sedikit {lama_teks(butuh)}, "
                                f"sedangkan waktumu total {lama_teks(sum(T))}",
                                "tambah hari, perpanjang jam, atau kurangi destinasi wajib")
        # Pra-cek 7: jumlah wajib muat
        if len(mand_local) > sum(M):
            raise PrecheckError(7, f"ada {len(mand_local)} destinasi wajib, padahal waktumu cuma cukup untuk "
                                f"{sum(M)} destinasi", "tambah hari, perpanjang jam, atau kurangi destinasi wajib")
    for d, daftar in locked.items():
        if len(daftar) > M[d]:
            raise PrecheckError(7, f"ada {len(daftar)} tempat dikunci di hari {d + 1}, padahal hari itu cuma muat "
                                f"{M[d]} tempat", "pindahkan sebagian ke hari lain")

    return Problem(
        trip=trip, dataset=dataset, moda=moda, vehicles=vehicles, D=D, hours=jam, T=T, cal_day=cal,
        nodes=nodes, S=S, C=C, dur=dur, interest=interest, main_tag=main_tag, t=t, dist=dist, c=c, k=k,
        window=window, M=M, min_d=min_d, mandatory=mand_local, locked=locked, weights=weights,
        weights_default=weights_default, skipped_days=skipped, tech_cut_days=tech_cut, removed=removed,
    )


def _prefix_count(nilai_terurut, batas):
    """max k: jumlah k nilai terkecil <= batas."""
    total, k = 0, 0
    for v in nilai_terurut:
        if total + v > batas:
            break
        total += v
        k += 1
    return k
