"""
LANGKAH 6b - DEKODER DAN FITNESS
Dekoder menelusuri slot tiap hari berurutan sambil mensimulasikan jam. Tempat yang tidak muat
(tidak terjangkau, tutup sebelum selesai, pulang lewat jam selesai, atau anggaran kumulatif habis)
dilewati. Karena itu setiap rencana PASTI layak dan tidak perlu penalti.

Fitness dibandingkan berurutan (leksikografis), lebih besar lebih baik:
  F = ( W, -U, V, -J, -B )
  W  banyaknya destinasi wajib yang masuk rute
  U  kekurangan terhadap minimum per hari = sum max(0, min_d - n_d)
  V  nilai minat = sum minat_i x f_i,  f_i = 0,7^(peringkat_i - 1) dalam kelompok tag utama
  J  jarak total (meter, termasuk pulang ke titik awal tiap hari)
  B  biaya total (Rp): ruas + tiket + parkir
"""
from dataclasses import dataclass, field

from .kromosom import node


@dataclass
class Visit:
    node: int  # indeks lokal kandidat
    tiba: int  # menit sejak 00.00
    mulai: int
    selesai: int
    biaya_ruas: int  # ruas masuk
    biaya_kunjungan: int
    jarak_m: int  # ruas masuk
    tempuh: int  # menit ruas masuk


@dataclass
class DayPlan:
    visits: list = field(default_factory=list)
    pulang: int = None  # jam tiba kembali di titik awal
    biaya_pulang: int = 0
    jarak_pulang: int = 0
    tempuh_pulang: int = 0
    skipped: list = field(default_factory=list)  # (node, alasan) yang dilewati dekoder


@dataclass
class Plan:
    days: list
    cost: int
    distance_m: int
    W: int
    U: int
    V: float
    fitness: tuple

    @property
    def distance_km(self):
        return self.distance_m / 1000

    @property
    def n_places(self):
        return sum(len(d.visits) for d in self.days)

    def route(self):
        return [[v.node for v in d.visits] for d in self.days]


def decode(problem, chrom):
    p = problem
    S = p.S
    budget = p.trip.budget
    biaya = 0  # selalu sudah memuat ongkos pulang dari posisi terakhir
    days = []
    for d in range(p.D):
        mulai_d, akhir_d = p.hours[d]
        posisi, waktu = S, mulai_d
        plan = DayPlan()
        for g in chrom[d]:
            if not g:
                continue
            x = node(g)
            tempuh = p.t[posisi][x]
            pulang_t = p.t[x][S]
            if tempuh is None or pulang_t is None or p.c[posisi][x] is None or p.c[x][S] is None:
                plan.skipped.append((x, "tidak terjangkau"))
                continue
            buka, tutup = p.window[d][x]
            tiba = waktu + tempuh
            mulai = max(tiba, buka)
            selesai = mulai + p.dur[x]
            if selesai > tutup:
                plan.skipped.append((x, "tutup sebelum kunjungan selesai"))
                continue
            if selesai + pulang_t > akhir_d:
                plan.skipped.append((x, "tidak sempat kembali sebelum jam selesai"))
                continue
            biaya_baru = biaya - p.c[posisi][S] + p.c[posisi][x] + p.k[x] + p.c[x][S]
            if biaya_baru > budget:
                plan.skipped.append((x, "anggaran tidak cukup"))
                continue
            plan.visits.append(Visit(x, tiba, mulai, selesai, p.c[posisi][x], p.k[x], p.dist[posisi][x], tempuh))
            posisi, waktu, biaya = x, selesai, biaya_baru
        if plan.visits:
            plan.biaya_pulang = p.c[posisi][S]
            plan.jarak_pulang = p.dist[posisi][S]
            plan.tempuh_pulang = p.t[posisi][S]
            plan.pulang = waktu + plan.tempuh_pulang
        days.append(plan)
    return evaluate_plan(problem, days, biaya)


def nilai_minat(problem, nodes, faktor=None):
    """V = sum minat_i x faktor^(peringkat-1); peringkat dalam kelompok tag utama menurut minat menurun, seri -> ID.
    faktor bawaan = problem.faktor_variasi (0,7); diisi lain untuk mengukur V dengan faktor acuan."""
    faktor = problem.faktor_variasi if faktor is None else faktor
    groups = {}
    for i in nodes:
        tag = problem.main_tag[i]
        if tag is not None and problem.interest[i] > 0:
            groups.setdefault(tag, []).append(i)
    V = 0.0
    for anggota in groups.values():
        anggota.sort(key=lambda i: (-problem.interest[i], problem.nodes[i]))
        for rank, i in enumerate(anggota):
            V += problem.interest[i] * faktor**rank
    return round(V, 9)


def evaluate_plan(problem, days, biaya):
    nodes = [v.node for d in days for v in d.visits]
    W = sum(1 for i in nodes if i in problem.mandatory)
    U = sum(max(0, problem.min_d[d] - len(days[d].visits)) for d in range(problem.D))
    V = nilai_minat(problem, nodes)
    J = sum(v.jarak_m for d in days for v in d.visits) + sum(d.jarak_pulang for d in days)
    return Plan(days=days, cost=biaya, distance_m=J, W=W, U=U, V=V, fitness=(W, -U, V, -J, -biaya))
