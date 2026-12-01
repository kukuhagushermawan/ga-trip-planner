"""
Uji perangkat lunak:
dekoder (kasus contoh), kapasitas dan kelayakan (10.000 kromosom acak), operator, pra-cek,
penyaringan, urutan fitness, keterulangan, moda, dan jam buka (termasuk jam buka yang diisi tim).
Ditambah uji untuk bentuk masukan, keluaran rencana, API UI web, perintah terminal, faktor variasi,
hyperparameter tuning, dan metode ga_tuned.

  python -m pytest
"""
import json
import random

import pytest

from ga.algoritma import GAConfig, run_ga, validate_config
from ga.data import (DIKECUALIKAN, SEHARIAN, Dataset, Destinasi, cari_destinasi, load_dataset, parse_destinasi,
                     parse_jam_buka, url_foto)
from ga.fitness import DayPlan, Visit, decode, evaluate_plan
from ga.kapasitas import PrecheckError, TripInput, build_problem
from ga.keluaran import cetak_rencana, susun_rencana
from ga.konfigurasi import MODA
from ga.kromosom import gene, is_valid, node, random_chromosome
from ga.masukan import config_dari_dict, parse_tags, trip_dari_dict
from ga.operators import apply_move, day_crossover, local_search, mutate, neighbours, normalize, repair
from ga.pembanding import dataset_bagian, decoder_only, greedy, optimum_kecil, random_search

# =====================================================================================================
# Kasus contoh: H titik awal, M Monas, B Museum BI, N Museum Nasional,
# K Kota Tua, A Ancol. Urutan dataset H, M, B, N, K, A sehingga ID B lebih kecil dari ID N.
# =====================================================================================================

H, M, B, N, K, A = range(6)
JAUH = (999, 999)  # pasangan yang tidak dipakai contoh
RUAS = {(H, M): (3, 15), (M, B): (5, 25), (H, B): (6, 30), (B, K): (1, 5), (H, K): (7, 30),
        (H, N): (4, 20), (N, K): (6, 25), (N, A): (11, 40), (H, A): (12, 45)}


def _jam(buka, tutup, tutup_hari=()):
    return tuple(None if d in tutup_hari else (buka, tutup) for d in range(7))


def contoh_dataset(h_destinasi=False, extra=None):
    dest = [
        Destinasi("ID001", H, "Hotel", 0, 0, ("hotel",), 20000 if h_destinasi else 0, 1 if h_destinasi else 0,
                  _jam(480, 1020) if h_destinasi else None),
        Destinasi("ID002", M, "Monas", 0, 0, ("sejarah",), 10000, 2, _jam(480, 960)),
        Destinasi("ID003", B, "Museum BI", 0, 0, ("museum", "sejarah"), 5000, 2, _jam(480, 930)),
        Destinasi("ID004", N, "Museum Nasional", 0, 0, ("museum",), 10000, 2.5, _jam(540, 960, tutup_hari={1})),
        Destinasi("ID005", K, "Kota Tua", 0, 0, ("sejarah",), 0, 3, _jam(540, 1080)),
        Destinasi("ID006", A, "Ancol", 0, 0, ("pantai",), 25000, 3, _jam(0, 1440)),
    ]
    ruas = dict(RUAS)
    if extra:  # destinasi tambahan untuk uji tertentu: (Destinasi, {(a, b): (km, menit) atau None})
        d, legs = extra
        dest.append(d)
        ruas.update(legs)
    n = len(dest)
    dist = [[0] * n for _ in range(n)]
    dur = [[0] * n for _ in range(n)]
    for a in range(n):
        for b in range(n):
            if a == b:
                continue
            v = ruas.get((a, b), ruas.get((b, a), JAUH))
            dist[a][b], dur[a][b] = (-1, -1) if v is None else (v[0] * 1000, v[1] * 60)
    return Dataset(dest, dist, dur)


def contoh_trip(**kw):
    base = dict(budget=1_500_000, days=2, start_day=1, hours=[(540, 1020)] * 2, adults=2, children=0, start=H,
                mode="taksi", tag_weights={"museum": 1, "sejarah": 0.5}, min_per_day=2, max_per_day=4)
    base.update(kw)
    return TripInput(**base)


def kromosom(problem, *days):
    """Bangun kromosom dari indeks dataset per hari (diisi 0 sampai M_d)."""
    out = []
    for d, row in enumerate(days):
        genes = [gene(problem.local(i)) for i in row]
        out.append(genes + [0] * (problem.M[d] - len(genes)))
    return out


@pytest.fixture(scope="module")
def contoh():
    return build_problem(contoh_dataset(), contoh_trip())


def test_contoh_kandidat_dan_kapasitas(contoh):
    p = contoh
    assert {p.nodes[i] for i in p.C[0]} == {M, B, K, A}  # N tutup hari Senin
    assert {p.nodes[i] for i in p.C[1]} == {M, B, N, K, A}
    assert p.M == [3, 3]
    assert p.min_d == [2, 2]
    assert p.vehicles == 1


def test_contoh_dekoder_rute_jam_biaya_dan_fitness(contoh):
    p = contoh
    plan = decode(p, kromosom(p, [M, B, K], [N, A]))
    h1, h2 = plan.days
    assert [p.nodes[v.node] for v in h1.visits] == [M, B]
    assert [(v.tiba, v.mulai, v.selesai) for v in h1.visits] == [(555, 555, 675), (700, 700, 820)]
    assert h1.pulang == 850  # 14.10
    assert h1.skipped == [(p.local(K), "tidak sempat kembali sebelum jam selesai")]  # pulang 17.15
    assert [p.nodes[v.node] for v in h2.visits] == [N, A]
    assert [(v.tiba, v.selesai) for v in h2.visits] == [(560, 710), (750, 930)]
    assert h2.pulang == 975  # 16.15
    assert plan.cost == 305_000 and plan.distance_m == 41_000
    assert plan.fitness == (0, 0, 2.2, -41_000, -305_000)


def test_contoh_pencarian_lokal(contoh):
    p = contoh
    awal = normalize(p, kromosom(p, [M, B, K], [N, A]))
    assert awal == kromosom(p, [M, B], [N, A])  # K yang dilewati dikosongkan
    rows, _ = neighbours(p, awal)
    ganti = apply_move(p, rows, ("ganti", 1, 1, p.local(K)))  # ganti A dengan K di hari 2
    plan = decode(p, ganti)
    assert [(v.tiba, v.selesai) for v in plan.days[1].visits] == [(560, 710), (735, 915)]
    assert plan.days[1].pulang == 945  # 15.45
    assert plan.fitness == (0, 0, 2.55, -31_000, -205_000)
    hasil = decode(p, local_search(p, awal, random.Random(42)))
    assert hasil.fitness >= (0, 0, 2.55, -31_000, -205_000)


def test_contoh_varian_kunjungi_titik_awal():
    ds = contoh_dataset(h_destinasi=True)
    p = build_problem(ds, contoh_trip(visit_start=True))
    assert p.M == [3, 3]
    plan = decode(p, kromosom(p, [H, M, B], []))
    assert [(v.tiba, v.selesai) for v in plan.days[0].visits] == [(540, 600), (615, 735), (760, 880)]
    assert plan.days[0].pulang == 910
    assert plan.cost == 140_000 and plan.distance_m == 14_000
    build_problem(ds, contoh_trip(visit_start=True, mandatory=(H,)))  # lolos pra-cek
    with pytest.raises(PrecheckError) as e:
        build_problem(ds, contoh_trip(mandatory=(H,)))
    assert e.value.nomor == 1


def test_simpan_sebagian_tempat_terkunci_tidak_berubah(contoh):
    p = build_problem(contoh_dataset(), contoh_trip(locked=((K, 2),)))
    k = p.local(K)
    assert k in p.mandatory
    rng = random.Random(1)
    for _ in range(300):
        c1, c2 = random_chromosome(p, rng), random_chromosome(p, rng)
        child = day_crossover(p, c1, c2, rng)
        mutate(p, child, 0.5, rng)
        repair(p, child, rng)
        assert child[1][0] == gene(k)
    r = run_ga(p, GAConfig(pop_size=20, generations=20, seed=3))
    assert r.chromosome[1][0] == gene(k)
    assert r.plan.days[1].visits[0].node == k


# =====================================================================================================
# Pra-cek: tiap baris punya kasus gagal dan kasus lolos
# =====================================================================================================


def _precheck(nomor, **kw):
    with pytest.raises(PrecheckError) as e:
        build_problem(contoh_dataset(h_destinasi=kw.pop("_h", False)), contoh_trip(**kw))
    assert e.value.nomor == nomor
    assert e.value.saran


def test_precheck_1_titik_awal():
    _precheck(1, mandatory=(H,), _h=True)
    _precheck(1, visit_start=True, avoid=(H,), _h=True)
    build_problem(contoh_dataset(True), contoh_trip(visit_start=True, mandatory=(H,)))
    build_problem(contoh_dataset(True), contoh_trip(avoid=(H,)))  # opsi mati: boleh


def test_precheck_2_wajib_dan_hindari():
    _precheck(2, mandatory=(K,), avoid=(K,))
    build_problem(contoh_dataset(), contoh_trip(mandatory=(K,), avoid=(A,)))


def test_precheck_3_tiket_wajib_melebihi_anggaran():
    _precheck(3, mandatory=(A,), budget=40_000)  # 2 x 25.000
    build_problem(contoh_dataset(), contoh_trip(mandatory=(M,), budget=50_000, min_per_day=None))


def test_precheck_4_wajib_tersaring():
    _precheck(4, mandatory=(N,), days=1, hours=[(540, 1020)])  # Museum Nasional tutup Senin
    build_problem(contoh_dataset(), contoh_trip(mandatory=(N,)))


def test_precheck_5_tidak_ada_kandidat():
    _precheck(5, avoid=(M, B, N, K, A))
    build_problem(contoh_dataset(), contoh_trip(avoid=(M, B, N, K), min_per_day=None))


def test_precheck_6_waktu_wajib_tidak_cukup():
    _precheck(6, mandatory=(M, B, K, A), days=1, hours=[(540, 1020)], min_per_day=None, max_per_day=None)
    build_problem(contoh_dataset(), contoh_trip(mandatory=(M, B), days=1, hours=[(540, 1020)]))


def test_precheck_7_jumlah_wajib_melebihi_kapasitas():
    _precheck(7, mandatory=(M, B), days=1, hours=[(540, 1020)], min_per_day=None, max_per_day=1)
    build_problem(contoh_dataset(), contoh_trip(mandatory=(M, B), days=1, hours=[(540, 1020)], max_per_day=2))


def test_precheck_8_minimum_melebihi_kapasitas():
    _precheck(8, min_per_day=4)
    build_problem(contoh_dataset(), contoh_trip(min_per_day=3))


def test_validasi_input():
    with pytest.raises(ValueError):
        build_problem(contoh_dataset(), contoh_trip(budget=0))
    with pytest.raises(ValueError):
        build_problem(contoh_dataset(), contoh_trip(min_per_day=3, max_per_day=2))
    with pytest.raises(ValueError):
        build_problem(contoh_dataset(), contoh_trip(hours=[(600, 540)] * 2))


# =====================================================================================================
# Penyaringan: tiap aturan buang punya satu kasus
# =====================================================================================================


def test_saring_daftar_hindari():
    p = build_problem(contoh_dataset(), contoh_trip(avoid=(K,)))
    assert K not in p.nodes and "melewatinya" in p.removed[K]


def test_saring_tutup_atau_jendela_lebih_pendek_dari_durasi():
    p = build_problem(contoh_dataset(), contoh_trip(days=1, hours=[(540, 1020)]))
    assert N not in p.nodes and "tutup" in p.removed[N]


def test_saring_tidak_terjangkau():
    X = Destinasi("ID007", 6, "Pulau", 0, 0, ("pantai",), 0, 1, None)
    ds = contoh_dataset(extra=(X, {(H, 6): None}))
    p = build_problem(ds, contoh_trip())
    assert 6 not in p.nodes and "tidak ada rute" in p.removed[6]


def test_saring_terlalu_jauh():
    p = build_problem(contoh_dataset(), contoh_trip(hours=[(540, 780)] * 2, min_per_day=None))
    assert A not in p.nodes and "terlalu jauh" in p.removed[A]  # 45 + 180 + 45 > 240


def test_saring_biaya_minimum_melebihi_anggaran():
    p = build_problem(contoh_dataset(), contoh_trip(budget=60_000, min_per_day=None))
    assert A not in p.nodes and "anggaran" in p.removed[A]  # 60.000 + 50.000 + 60.000
    assert M in p.nodes  # 15.000 + 20.000 + 15.000


# =====================================================================================================
# Urutan fitness (W, -U, V, -J, -B)
# =====================================================================================================


def test_fitness_berurutan_tiap_kriteria(contoh):
    p = contoh
    m, b, n, k = (p.local(x) for x in (M, B, N, K))

    def plan(rute, jarak=1000):
        days = []
        for row in rute:
            dp = DayPlan(visits=[Visit(i, 0, 0, 0, 0, 0, jarak, 0) for i in row])
            days.append(dp)
        return days

    # V: dua rencana yang hanya beda V (K minat 0,5 vs A minat 0; jarak dan biaya sama)
    lebih_minat = evaluate_plan(p, plan([[m, b], [n, k]]), 100)
    kurang_minat = evaluate_plan(p, plan([[m, b], [n, p.local(A)]]), 100)
    assert lebih_minat.V > kurang_minat.V and lebih_minat.fitness > kurang_minat.fitness
    assert evaluate_plan(p, plan([[m, k], [n, b]]), 100).V == lebih_minat.V  # V tidak bergantung urutan
    # J: hanya beda jarak
    dekat = evaluate_plan(p, plan([[m, b], [n, k]], 1000), 100)
    jauh = evaluate_plan(p, plan([[m, b], [n, k]], 2000), 100)
    assert dekat.fitness > jauh.fitness
    # B: hanya beda biaya
    assert evaluate_plan(p, plan([[m, b], [n, k]]), 100).fitness > evaluate_plan(p, plan([[m, b], [n, k]]), 200).fitness
    # U lebih penting dari V: hari 2 kurang dari minimum walau V lebih besar
    penuh = evaluate_plan(p, plan([[m, k], [b, n]]), 999_999)
    kurang = evaluate_plan(p, plan([[m, b, n], [k]]), 0)
    assert kurang.U == 1 and penuh.U == 0 and penuh.fitness > kurang.fitness
    # W paling penting: rencana yang memuat destinasi wajib menang walau U dan V lebih buruk
    pw = build_problem(contoh_dataset(), contoh_trip(mandatory=(K,)))
    kw, mw, bw, nw = (pw.local(x) for x in (K, M, B, N))
    with_k = evaluate_plan(pw, plan([[kw], []]), 0)
    without_k = evaluate_plan(pw, plan([[mw, bw], [nw, pw.local(A)]]), 0)
    assert with_k.W == 1 and without_k.W == 0 and with_k.fitness > without_k.fitness


def test_faktor_variasi_dan_tag_utama(contoh):
    p = contoh
    m, b, n, k = (p.local(x) for x in (M, B, N, K))
    assert p.main_tag[b] == "museum"  # bobot museum 1 > sejarah 0,5
    v = evaluate_plan(p, [DayPlan(visits=[Visit(i, 0, 0, 0, 0, 0, 0, 0) for i in (m, b, n, k)]), DayPlan()], 0).V
    assert v == pytest.approx(1 + 0.7 + 0.5 + 0.7 * 0.5)


def test_faktor_variasi_bisa_diatur(contoh):
    """Faktor variasi jadi atribut Problem (bawaan 0,7) dan parameter GAConfig untuk tuning."""
    from dataclasses import replace

    from ga.fitness import nilai_minat

    p = contoh
    nodes = [p.local(x) for x in (M, B, N, K)]
    assert p.faktor_variasi == 0.7
    assert nilai_minat(p, nodes, faktor=0.5) == pytest.approx(1 + 0.5 + 0.5 + 0.5 * 0.5)
    assert nilai_minat(replace(p, faktor_variasi=0.5), nodes) == nilai_minat(p, nodes, faktor=0.5)
    for salah in (0, 1.2):
        with pytest.raises(ValueError):
            validate_config(GAConfig(faktor_variasi=salah))
    hasil = run_ga(p, GAConfig(pop_size=10, generations=5, seed=1, faktor_variasi=0.9))
    v_ulang = nilai_minat(p, [v.node for d in hasil.plan.days for v in d.visits])  # dinilai ulang dengan 0,7
    assert hasil.plan.V >= v_ulang  # faktor 0,9 tidak pernah memberi V lebih kecil daripada 0,7


def test_bobot_kosong_semua_tag_bobot_satu():
    p = build_problem(contoh_dataset(), contoh_trip(tag_weights={}))
    assert p.weights_default and all(x == 1 for x in p.interest)


# =====================================================================================================
# Moda: jumlah kendaraan dan biaya per kunjungan, tiket anak
# =====================================================================================================


@pytest.mark.parametrize("mode,harapan", [("taksi", [1, 1, 1, 1, 2]), ("mobil", [1, 1, 1, 1, 2]),
                                          ("motor", [1, 1, 2, 2, 3])])
def test_moda_jumlah_kendaraan_dan_biaya(mode, harapan):
    for orang, kendaraan in zip(range(1, 6), harapan):
        p = build_problem(contoh_dataset(), contoh_trip(mode=mode, adults=orang, min_per_day=None))
        assert p.vehicles == kendaraan
        moda = MODA[mode]
        assert p.k[p.local(M)] == 10000 * orang + moda.parkir * kendaraan
        assert p.c[p.S][p.local(M)] == moda.biaya_ruas(3000, kendaraan)


def test_moda_biaya_ruas_dibulatkan_ke_atas():
    assert MODA["taksi"].biaya_ruas(3000, 1) == 15000
    assert MODA["mobil"].biaya_ruas(12000, 1) == 10000
    assert MODA["mobil"].biaya_ruas(1, 1) == 1  # 0,83 -> 1
    assert MODA["motor"].biaya_ruas(40000, 3) == 30000


def test_tiket_anak():
    ds = contoh_dataset()
    p = build_problem(ds, contoh_trip(adults=2, children=1))
    assert p.k[p.local(M)] == 3 * 10000  # tiket anak kosong -> harga dewasa
    ds.destinasi[M] = Destinasi("ID002", M, "Monas", 0, 0, ("sejarah",), 10000, 2, _jam(480, 960), ticket_child=4000)
    p = build_problem(ds, contoh_trip(adults=2, children=1))
    assert p.k[p.local(M)] == 2 * 10000 + 4000


# =====================================================================================================
# Jam buka: tiap aturan membaca jam buka
# =====================================================================================================


def _periode(d, a, b, dc=None):
    p = {"open": {"day": d, "time": a}}
    if b is not None:
        p["close"] = {"day": d if dc is None else dc, "time": b}
    return p


def test_jam_buka_aturan():
    assert parse_jam_buka(None) is None  # tanpa data
    assert parse_jam_buka({"periods": []}) is None
    assert parse_jam_buka({"periods": [_periode(0, "0000", None)]}) == (SEHARIAN,) * 7  # 24 jam
    jam = parse_jam_buka({"periods": [_periode(1, "0900", "1700"), _periode(2, "2000", "0200", dc=3),
                                      _periode(5, "0800", "1130"), _periode(5, "1300", "1530")]})
    assert jam[1] == (540, 1020)  # tutup hari yang sama
    assert jam[2] == (1200, 1440)  # tutup hari berikutnya -> 24.00
    assert jam[5] == (480, 690)  # dua periode -> yang terpanjang
    assert jam[0] is None and jam[3] is None  # tidak ada periode -> tutup


@pytest.fixture(scope="module")
def real():
    return load_dataset()


def test_jam_buka_dataset_nyata(real):
    bi = cari_destinasi(real, "Museum Bank Indonesia")
    assert bi.jam_buka(5) == (480, 720)  # Jumat 08.00-12.00 dan 13.00-15.30 -> sesi terpanjang
    mandiri = cari_destinasi(real, "Museum Mandiri")
    assert mandiri.jam_buka(1) is None  # Senin tutup
    assert mandiri.jam_buka(2) == (540, 960)
    tim = cari_destinasi(real, "Taman Ismail Marzuki")
    assert tim.jam_buka(0) == (480, 1440) and tim.jam_buka(1) == (480, 1440)  # tutup lewat tengah malam
    assert cari_destinasi(real, "Tugu Kunstkring Paleis").jam_buka(3) == (660, 1440)  # tutup 00.00
    assert cari_destinasi(real, "Istiqlal Mosque").jam_buka(3) == SEHARIAN  # 24 jam
    aditya = cari_destinasi(real, "Aditya Jaya Temple")  # 24 jam pada hari tertentu saja
    assert aditya.jam_buka(2) == SEHARIAN and aditya.jam_buka(0) == (480, 1380)
    # tempat tanpa data jam buka dianggap buka sepanjang hari
    tanpa = parse_destinasi('{"places": [{"name": "X", "tags": ["museum"], "ticketPrice": "0", '
                            '"visitDuration": "1", "geometry": {"location": {"lat": 0, "lng": 0}}}]}')[0]
    assert not tanpa.punya_jam_buka and tanpa.jam_buka(1) == SEHARIAN and tanpa.opening_basis is None


def test_jumlah_data_jam_buka(real):
    assert len(real.destinasi) == 201
    kandidat = [d for d in real.destinasi if d.name not in DIKECUALIKAN]
    assert len(DIKECUALIKAN) == 53 and len(kandidat) == 148
    # semua kandidat punya jam buka yang sumbernya tercatat; tidak ada lagi jam perkiraan
    assert all(d.punya_jam_buka and d.opening_source for d in kandidat)
    asal = [d.opening_basis for d in kandidat]
    assert (asal.count("gmaps"), asal.count("web"), asal.count("dataset")) == (128, 11, 9)
    assert all("Google Maps" in d.opening_source for d in kandidat if d.opening_basis == "gmaps")
    # tempat tanpa jam yang bisa dipastikan tidak punya jam sama sekali dan selalu dikecualikan
    tanpa = [d for d in real.destinasi if not d.punya_jam_buka]
    assert tanpa and all(d.name in DIKECUALIKAN for d in tanpa)


def test_foto_destinasi(real):
    kandidat = [d for d in real.destinasi if d.name not in DIKECUALIKAN]
    asal = [d.photo_source for d in kandidat]
    assert (asal.count("dataset"), asal.count("wikimedia"), asal.count("web"), asal.count("arsip")) == (79, 36, 22, 11)
    # setiap kandidat punya foto beserta kreditnya
    assert all(d.photo.startswith("https://") and d.photo_credit for d in kandidat)
    assert all(d.photo.startswith("https://web.archive.org/web/") for d in kandidat if d.photo_source == "arsip")
    assert all("CC" in d.photo_credit or "Public domain" in d.photo_credit
               for d in kandidat if d.photo_source == "wikimedia")  # lisensi bebas tercatat
    wiki = "https://upload.wikimedia.org/wikipedia/commons/"
    assert url_foto(wiki + "3/38/A.jpg") == wiki + "thumb/3/38/A.jpg/500px-A.jpg"
    assert url_foto(wiki + "thumb/7/79/B.jpg/220px-B.jpg") == wiki + "thumb/7/79/B.jpg/500px-B.jpg"
    assert url_foto("contoh.com/c.jpg") == "https://contoh.com/c.jpg" and url_foto(None) == ""


def test_jam_tambahan_dataset_nyata(real):
    wayang = cari_destinasi(real, "Wayang Museum")
    assert wayang.opening_basis == "gmaps" and wayang.jam_buka(1) is None and wayang.jam_buka(2) == (540, 900)
    air_mancur = cari_destinasi(real, "Monas Dancing Fountain")
    assert air_mancur.jam_buka(6) == (1170, 1260) and air_mancur.jam_buka(3) is None
    assert cari_destinasi(real, "Taman Menteng").jam_buka(1) == SEHARIAN
    assert cari_destinasi(real, "Museum Transportasi").opening_basis == "gmaps"
    assert cari_destinasi(real, "Museum Bank Indonesia").jam_buka(2) == (480, 720)  # dua sesi -> sesi terpanjang


# =====================================================================================================
# Properti pada data nyata: kapasitas dan kelayakan (10.000 kromosom acak)
# =====================================================================================================


def _trip_nyata(real, **kw):
    base = dict(start=cari_destinasi(real, "National Monument").index, days=2, budget=400_000,
                hours=[(540, 780), (600, 1020)], tag_weights={"museum": 1, "history": 0.5})
    base.update(kw)
    return TripInput(**base)


def _cek_layak(p, plan):
    biaya = 0
    for d, day in enumerate(plan.days):
        pos, waktu = p.S, p.hours[d][0]
        for v in day.visits:
            buka, tutup = p.window[d][v.node]
            assert v.tiba == waktu + p.t[pos][v.node]
            assert v.mulai == max(v.tiba, buka) and v.selesai == v.mulai + p.dur[v.node] <= tutup
            assert v.node in p.C[d]
            biaya += p.c[pos][v.node] + p.k[v.node]
            pos, waktu = v.node, v.selesai
        if day.visits:
            assert day.pulang == waktu + p.t[pos][p.S] <= p.hours[d][1]
            biaya += p.c[pos][p.S]
    assert biaya == plan.cost <= p.trip.budget


@pytest.mark.parametrize("visit_start", [False, True])
@pytest.mark.parametrize("budget,hours", [(30_000, [(540, 660), (600, 780)]), (400_000, [(540, 780), (600, 1020)])])
def test_properti_kapasitas_dan_kelayakan_10000(real, monkeypatch, visit_start, budget, hours):
    """M_d harus batas atas yang sah: tidak ada rute layak yang lebih panjang dari M_d. Batas teknis 8
    selalu memotong pada data nyata, jadi untuk uji ini dimatikan supaya yang diuji rumus waktu/anggaran."""
    import ga.kapasitas as kapasitas

    monkeypatch.setattr(kapasitas, "BATAS_TEKNIS_SLOT", 100)
    p = build_problem(real, _trip_nyata(real, visit_start=visit_start, budget=budget, hours=hours))
    assert all(0 < m < 100 for m in p.M) and not p.tech_cut_days
    rng = random.Random(7)
    for it in range(10_000):
        # baris lebih panjang dari M_d (M_d + 4 slot): dekoder tetap tidak boleh menerima > M_d tempat.
        # Separuh acak murni, separuh tetangga terdekat dari tempat acak (rute rapat, paling menekan batas).
        chrom, pakai = [], set()
        for d in range(p.D):
            calon = [i for i in p.C[d] if i not in pakai]
            L = min(len(calon), p.M[d] + 4)
            if it % 2 == 0:
                row = rng.sample(calon, L)
            else:
                row = [rng.choice(calon)]
                sisa = set(calon) - set(row)
                while len(row) < L:
                    last = row[-1]
                    nxt = min(sisa, key=lambda j: (p.t[last][j] if p.t[last][j] is not None else 10**9, j))
                    row.append(nxt)
                    sisa.discard(nxt)
            pakai.update(row)
            chrom.append([gene(i) for i in row])
        plan = decode(p, chrom)
        for d in range(p.D):
            assert len(plan.days[d].visits) <= p.M[d]
        _cek_layak(p, plan)


def test_properti_kelayakan_kromosom_populasi(real):
    p = build_problem(real, _trip_nyata(real, days=3, hours=None, budget=300_000, mode="motor", adults=3))
    rng = random.Random(11)
    for _ in range(2_000):
        c = random_chromosome(p, rng)
        assert is_valid(p, c)
        _cek_layak(p, decode(p, c))


# =====================================================================================================
# Operator: tidak ada duplikat, semua slot dalam C_d, semua wajib ada
# =====================================================================================================


def test_operator_menjaga_aturan(real):
    must = tuple(cari_destinasi(real, x).index for x in ("Jakarta History Museum", "Ragunan Zoo"))
    p = build_problem(real, _trip_nyata(real, days=3, hours=None, budget=1_500_000, mandatory=must))
    rng = random.Random(5)
    pop = [random_chromosome(p, rng) for _ in range(30)]
    for _ in range(2_000):
        child = day_crossover(p, rng.choice(pop), rng.choice(pop), rng)
        assert is_valid(p, child)
        mutate(p, child, 0.3, rng)
        repair(p, child, rng)
        assert is_valid(p, child)
        hadir = {node(g) for row in child for g in row if g}
        assert p.mandatory <= hadir
        pop[rng.randrange(len(pop))] = child


# =====================================================================================================
# Keterulangan dan pembanding
# =====================================================================================================


def test_benih_sama_rencana_sama(real):
    p = build_problem(real, _trip_nyata(real, days=2, hours=None, budget=1_000_000))
    cfg = GAConfig(pop_size=30, generations=25, seed=9)
    r1, r2 = run_ga(p, cfg), run_ga(p, cfg)
    assert r1.chromosome == r2.chromosome and r1.plan.fitness == r2.plan.fitness and r1.history == r2.history
    assert r1.plan.fitness >= r1.plan_before_ls.fitness  # pencarian lokal tidak memperburuk
    _cek_layak(p, r1.plan)


def test_pembanding_layak(real):
    p = build_problem(real, _trip_nyata(real, days=2, hours=None, budget=500_000))
    _, gp = greedy(p)
    _cek_layak(p, gp)
    assert gp.n_places > 0
    _, rp = random_search(p, evaluations=200, seed=1)
    _, dp = decoder_only(p, pop_size=100, seed=1)
    _cek_layak(p, rp)
    assert rp.fitness >= dp.fitness  # 200 kromosom pertama memuat 100 kromosom yang sama


# =====================================================================================================
# Masukan, keluaran, UI web, dan terminal
# =====================================================================================================


def test_masukan_dari_kamus(real):
    trip = trip_dari_dict({"titik_awal": "National Monument", "hari": 2, "hari_mulai": "sabtu",
                           "jam": ["08:30", "16:00"], "wajib": ["ID028"], "kunci": [["ID020", 2]],
                           "minat": {"museum": 1}, "moda": "mobil"}, real)
    assert trip.start == cari_destinasi(real, "ID007").index and trip.start_day == 6
    assert trip.hours == [(510, 960), (510, 960)] and trip.mode == "mobil"
    assert trip.mandatory == (27,) and trip.locked == ((19, 2),)
    per_hari = trip_dari_dict({"titik_awal": "ID007", "hari": 2, "jam": [["08:00", "12:00"], ["10:00", "20:00"]]}, real)
    assert per_hari.hours == [(480, 720), (600, 1200)]
    assert trip_dari_dict({"titik_awal": "ID007"}, real).hours is None  # bawaan 09.00-17.00
    with pytest.raises(ValueError):
        trip_dari_dict({"titik_awal": "Tempat Yang Tidak Ada"}, real)
    with pytest.raises(ValueError):
        trip_dari_dict({"hari": 2}, real)  # titik awal wajib
    assert parse_tags("museum=1, history=0.5,beach") == {"museum": 1, "history": 0.5, "beach": 1}


def test_konfigurasi_ga_divalidasi():
    assert config_dari_dict({"ga": {"seed": 3, "generasi": 10}}).seed == 3
    with pytest.raises(ValueError):
        config_dari_dict({"ga": {"populasi": 2}})
    with pytest.raises(ValueError):
        validate_config(GAConfig(tournament_k=1))


def test_keluaran_lengkap_dan_konsisten(real):
    p = build_problem(real, _trip_nyata(real, days=2, hours=None, budget=600_000,
                                        mandatory=(cari_destinasi(real, "Wayang Museum").index,)))
    hasil = run_ga(p, GAConfig(pop_size=20, generations=10, seed=4))
    r = susun_rencana(p, hasil)
    json.dumps(r)  # bisa dikirim ke UI web apa adanya
    assert [len(h["kunjungan"]) for h in r["hari"]] == r["ringkasan"]["per_hari"]
    assert sum(h["biaya"] for h in r["hari"]) == r["ringkasan"]["biaya"] == hasil.plan.cost
    assert sum(r["ringkasan"]["rincian_biaya"].values()) == hasil.plan.cost
    assert sum(h["jarak_m"] for h in r["hari"]) == r["ringkasan"]["jarak_m"]
    assert r["fitness"][0] == r["ringkasan"]["wajib_masuk"] == 1  # Wayang Museum masuk rencana
    for h in r["hari"]:
        for v in h["kunjungan"]:
            assert v["alasan"] and v["jam_dasar"] in ("gmaps", "web", "dataset")
            assert v["jam_buka"][0] <= v["mulai"] and v["selesai"] <= v["jam_buka"][1]
    assert not any("perkiraan" in w for w in r["peringatan"])  # semua jam buka diperlakukan sebagai pasti
    teks = cetak_rencana(r)
    assert "RINGKASAN" in teks and "Museum Wayang" in teks  # nama tampil (name_id)


def test_ui_web_api():
    import app

    status, ok = app.susun({"titik_awal": "ID007", "hari": 1, "minat": {"museum": 1},
                            "ga": {"populasi": 10, "generasi": 5}})
    assert status == 200 and ok["ok"] and ok["rencana"]["hari"][0]["kunjungan"]
    json.dumps(ok)
    _, gagal = app.susun({"titik_awal": "ID007", "wajib": ["ID007"]})
    assert gagal == {"ok": False, "jenis": "pracek", "nomor": 1, "alasan": gagal["alasan"], "saran": gagal["saran"]}
    _, salah = app.susun({"titik_awal": "ID007", "anggaran": 0})
    assert salah["jenis"] == "masukan" and "anggaran" in salah["alasan"]
    status, besar = app.susun({"titik_awal": "ID007", "ga": {"generasi": 5000}})
    assert status == 400 and not besar["ok"]
    data = app.data_awal()
    assert len(data["destinasi"]) == 148 and all(d["jam"] for d in data["destinasi"])
    assert {t["kode"] for t in data["tag"]} == {t for d in data["destinasi"] for t in d["tags"]}


def test_terminal_main(capsys):
    import main

    assert main.main(["--start", "ID007", "--days", "1", "--gens", "5", "--pop", "10", "--tags", "museum=1"]) == 0
    assert "JADWAL PERJALANAN" in capsys.readouterr().out
    assert main.main(["--start", "ID007", "--must", "ID007"]) == 2
    assert "Pra-cek 1 gagal" in capsys.readouterr().out


# =====================================================================================================
# Acuan optimum pada instans kecil
# =====================================================================================================


def test_optimum_kasus_contoh():
    """Tanpa minimum per hari, optimum kasus contoh adalah V = 2,55 (rencana akhir kasus contoh)."""
    p = build_problem(contoh_dataset(), contoh_trip(min_per_day=0))
    plan, tuntas = optimum_kecil(p)
    assert tuntas and plan.V == pytest.approx(2.55)
    _cek_layak(p, plan)
    with pytest.raises(ValueError):
        optimum_kecil(build_problem(contoh_dataset(), contoh_trip()))  # minimum 2 per hari: tidak didukung


def test_tuning_ruang_konfigurasi():
    import tuning

    ks = tuning.acak_konfigurasi(60)
    assert len(ks) == 60 and ks[0] == dict(id=0, **tuning.BAWAAN)
    tanpa_id = [tuple(sorted((a, b) for a, b in k.items() if a != "id")) for k in ks]
    assert len(set(tanpa_id)) == 60  # tidak ada konfigurasi kembar
    for k in ks[1:]:
        assert k["populasi"] in tuning.POPULASI and 0.5 <= k["pc"] <= 1 and 0.01 <= k["pm"] <= 0.2
        assert 0 <= k["elit"] <= 5 and 2 <= k["turnamen"] <= 7 and 0.5 <= k["variasi"] <= 0.9
        cfg = tuning.ke_ga(k, 101)
        validate_config(cfg)
        # anggaran dekode sama untuk semua konfigurasi: generasi = 20.000 / populasi
        assert cfg.generations == tuning.ANGGARAN_DEKODE // k["populasi"]
        assert tuning.ANGGARAN_DEKODE - k["populasi"] < cfg.generations * cfg.pop_size <= tuning.ANGGARAN_DEKODE
    assert list(tuning.BENIH_TUNING) == [101, 102, 103, 104, 105]  # terpisah dari benih evaluasi 1-30


def test_tuning_memilih_median_per_skenario():
    import tuning

    ks = [dict(id=0, **tuning.BAWAAN), dict(id=1, **tuning.BAWAAN)]
    baris = []
    for s, (v0, v1) in {"a": ([5, 5, 5], [6, 6, 6]), "b": ([1, 1, 1], [0.9, 0.9, 0.9])}.items():
        baris += [dict(konfigurasi=0, skenario=s, V=v) for v in v0] + [dict(konfigurasi=1, skenario=s, V=v) for v in v1]
    hasil = tuning.ringkas(ks, baris)
    # rata-rata median: konfigurasi 1 = (6 + 0,9) / 2 = 3,45 > konfigurasi 0 = (5 + 1) / 2 = 3
    assert [r["id"] for r in hasil] == [1, 0] and hasil[0]["median_V"] == pytest.approx(3.45)
    assert hasil[0]["median_a"] == 6 and hasil[0]["peringkat"] == 1


def test_eksperimen_ga_tuned(real):
    import eksperimen

    p = build_problem(real, _trip_nyata(real, days=1, hours=None, budget=500_000))
    tuned = dict(populasi=10, pc=0.9, pm=0.05, elit=1, turnamen=3, variasi=0.5)
    hasil = eksperimen.jalankan(p, 1, 4, 10, tuned)
    assert {"ga", "ga_tanpa_ls", "acak", "dekoder", "ga_tuned"} <= set(hasil)  # rakus dihitung sekali di luar
    assert hasil["ga_tuned"]["V"] >= 0


def test_optimum_tidak_kalah_dari_ga(real):
    import eksperimen

    p = eksperimen.instans_kecil(real, n=10)
    plan, tuntas = optimum_kecil(p)
    assert tuntas
    _cek_layak(p, plan)
    for seed in (1, 2):
        assert run_ga(p, GAConfig(pop_size=30, generations=30, seed=seed)).plan.V <= plan.V + 1e-9
    bagian = dataset_bagian(real, [0, 5, 9])
    assert [d.index for d in bagian.destinasi] == [0, 1, 2]
    assert bagian.distance_m[1][2] == real.distance_m[5][9]
