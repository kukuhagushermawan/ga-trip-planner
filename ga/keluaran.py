"""
LANGKAH 7 - RENCANA WISATA (keluaran)
Mengubah hasil GA menjadi rencana yang bisa dibaca, sesuai tabel Keluaran di dokumen rancangan:

  per hari     tempat berurutan: jam tiba, mulai, selesai, dan jam kembali ke titik awal
  per tempat   nama, tag, tiket, parkir, nilai minat, jam buka hari itu
  per ruas     jarak (km), waktu tempuh (menit), biaya
  ringkasan    total biaya dan sisa anggaran, total jarak, total nilai, jumlah tempat per hari
  peringatan   wajib yang tidak masuk, minimum tidak terpenuhi, hari dilewati, batas teknis,
               tempat tanpa data jam buka, bobot minat kosong
  alasan       tag yang cocok dengan minat dan alasan urutannya

Hasilnya kamus biasa (bisa langsung dijadikan JSON untuk UI web, atau dicetak di terminal).
"""
from .kapasitas import rp
from .konfigurasi import HARI, LABEL_TAG
from .masukan import format_jam


def alasan(problem, prev, i, d):
    """Satu kalimat: kenapa tempat i dipilih dan kenapa dikunjungi sesudah `prev` pada hari d."""
    p = problem
    ds = p.dest(i)
    if any(i in daftar for daftar in p.locked.values()):
        kenapa = "Kamu menguncinya di hari ini"
    elif i in p.mandatory:
        kenapa = "Termasuk destinasi wajib dikunjungi"
    elif p.weights_default:
        kenapa = "Dipilih karena searah dengan rute"
    else:
        cocok = [LABEL_TAG.get(t, t) for t in ds.tags if p.weights.get(t, 0) > 0]
        kenapa = ("Cocok dengan minatmu pada " + " dan ".join(cocok)) if cocok else "Mengisi sisa waktu di hari ini"
    asal = "lokasi awal" if prev == p.S else "destinasi sebelumnya"
    menit = p.t[prev][i]
    lain = sorted(p.t[prev][j] for j in p.C[d] if j != prev and p.t[prev][j] is not None)
    urut = 1 + sum(1 for x in lain if x < menit)
    jarak = "di lokasi yang sama" if menit == 0 else f"{menit} menit dari {asal}"
    dekat = ", yang paling dekat" if urut == 1 and menit else ""
    return f"{kenapa}. Letaknya {jarak}{dekat}"


def _tempat(problem, i):
    d = problem.dest(i)
    return {"id": d.id, "nama": d.name, "tags": list(d.tags), "lat": d.lat, "lng": d.lng,
            "foto": d.photo, "foto_kredit": d.photo_credit}


def susun_rencana(problem, result):
    """Problem + GAResult -> kamus rencana lengkap."""
    p, plan, trip = problem, result.plan, problem.trip
    terkunci = {i for daftar in p.locked.values() for i in daftar}
    parkir = p.moda.parkir * p.vehicles

    hari = []
    for d, day in enumerate(plan.days):
        mulai_d, akhir_d = p.hours[d]
        kunjungan, prev = [], p.S
        for v in day.visits:
            ds = p.dest(v.node)
            buka, tutup = p.window[d][v.node]
            kunjungan.append({
                **_tempat(p, v.node),
                "tiba": v.tiba, "mulai": v.mulai, "selesai": v.selesai, "tunggu": v.mulai - v.tiba,
                "ruas": {"jarak_m": v.jarak_m, "tempuh": v.tempuh, "biaya": v.biaya_ruas},
                "tiket": v.biaya_kunjungan - parkir, "parkir": parkir,
                "minat": round(p.interest[v.node], 3),
                "jam_buka": [buka, tutup], "jam_dasar": ds.opening_basis, "jam_sumber": ds.opening_source,
                "wajib": v.node in p.mandatory, "terkunci": v.node in terkunci,
                "alasan": alasan(p, prev, v.node, d),
            })
            prev = v.node
        pulang = None
        if day.visits:
            pulang = {"jam": day.pulang, "jarak_m": day.jarak_pulang, "tempuh": day.tempuh_pulang,
                      "biaya": day.biaya_pulang}
        hari.append({
            "ke": d + 1,
            "nama_hari": HARI[p.cal_day[d]].capitalize(),
            "mulai": mulai_d, "selesai": akhir_d,
            "dilewati": d in p.skipped_days,
            "minimum": p.min_d[d], "maksimum": p.M[d],
            "kunjungan": kunjungan,
            "pulang": pulang,
            "biaya": sum(v.biaya_ruas + v.biaya_kunjungan for v in day.visits) + day.biaya_pulang,
            "jarak_m": sum(v.jarak_m for v in day.visits) + day.jarak_pulang,
        })

    semua = [v for h in hari for v in h["kunjungan"]]
    rincian = {
        "tiket": sum(v["tiket"] for v in semua),
        "parkir": sum(v["parkir"] for v in semua),
        "transport": sum(v["ruas"]["biaya"] for v in semua) + sum(h["pulang"]["biaya"] for h in hari if h["pulang"]),
    }
    return {
        "masukan": {
            "anggaran": trip.budget, "hari": trip.days, "hari_mulai": HARI[trip.start_day].capitalize(),
            "dewasa": trip.adults, "anak": trip.children,
            "moda": p.moda.nama, "kendaraan": p.vehicles,
            "titik_awal": _tempat(p, p.S), "kunjungi_titik_awal": trip.visit_start,
            "minat": p.weights, "minat_bawaan": p.weights_default,
            "kandidat": p.n,
        },
        "hari": hari,
        "ringkasan": {
            "biaya": plan.cost, "sisa": trip.budget - plan.cost, "jarak_m": plan.distance_m,
            "rincian_biaya": rincian,
            "nilai": round(plan.V, 3), "tempat": plan.n_places,
            "per_hari": [len(d.visits) for d in plan.days],
            "wajib_masuk": plan.W, "wajib_total": len(p.mandatory), "kekurangan_minimum": plan.U,
        },
        "fitness": [plan.W, -plan.U, round(plan.V, 6), -plan.distance_m, -plan.cost],
        "peringatan": peringatan(p, plan),
        "ga": {
            "generasi": result.generations_run, "berhenti": result.stopped_by,
            "generasi_terbaik": result.best_generation, "dekode": result.evaluations,
            "detik": round(result.seconds, 2), "nilai_sebelum_ls": round(result.plan_before_ls.V, 3),
            "riwayat_nilai": [round(f[2], 4) for f in result.history],
        },
    }


def peringatan(problem, plan):
    p = problem
    warn = []
    hadir = {v.node for d in plan.days for v in d.visits}
    for i in sorted(p.mandatory - hadir):
        warn.append(f"{p.dest(i).name} tidak bisa masuk karena waktu atau anggarannya tidak cukup.")
    for d, day in enumerate(plan.days):
        if d not in p.skipped_days and len(day.visits) < p.min_d[d]:
            warn.append(f"Hari {d + 1} cuma dapat {len(day.visits)} tempat, kurang dari minimum {p.min_d[d]} tempat.")
    for d in p.skipped_days:
        warn.append(f"Hari {d + 1} kosong karena tidak ada tempat yang sempat dikunjungi di jam itu.")
    for d in p.tech_cut_days:
        if len(plan.days[d].visits) >= p.M[d]:
            warn.append(f"Hari {d + 1} sudah penuh. Satu hari paling banyak {p.M[d]} tempat supaya tidak terlalu padat.")
    dikunjungi = [p.dest(i) for i in sorted(hadir, key=lambda i: p.nodes[i])]
    tanpa = [d.name for d in dikunjungi if not d.punya_jam_buka]
    if tanpa:
        warn.append("Jam buka tempat ini belum ada di data, jadi dianggap buka seharian: " + ", ".join(tanpa) + ".")
    if p.weights_default:
        warn.append("Kamu belum mengisi minat, jadi semua jenis tempat dianggap sama menariknya.")
    return warn


def cetak_rencana(r):
    """Kamus rencana -> teks untuk terminal."""
    m = r["masukan"]
    baris = [f"\nJADWAL PERJALANAN ({m['moda']}, {m['kendaraan']} kendaraan, lokasi awal {m['titik_awal']['nama']})"]
    for h in r["hari"]:
        judul = f"Hari {h['ke']} ({h['nama_hari']}, {format_jam(h['mulai'])}-{format_jam(h['selesai'])})"
        if h["dilewati"]:
            baris.append(f"\n{judul}: dilewati, tidak ada tempat yang muat")
            continue
        if not h["kunjungan"]:
            baris.append(f"\n{judul}: tidak ada kunjungan")
            continue
        baris.append(f"\n{judul}  biaya {rp(h['biaya'])}")
        baris.append(f"  berangkat {format_jam(h['mulai'])} dari {m['titik_awal']['nama']}")
        for k, v in enumerate(h["kunjungan"], 1):
            ruas = v["ruas"]
            tunggu = f"  (menunggu buka {v['tunggu']} menit)" if v["tunggu"] else ""
            baris.append(f"  {k}. {v['nama']} [{v['id']}]")
            baris.append(f"     ruas: {ruas['jarak_m'] / 1000:.1f} km, {ruas['tempuh']} menit, {rp(ruas['biaya'])}")
            baris.append(f"     tiba {format_jam(v['tiba'])}, mulai {format_jam(v['mulai'])}, "
                         f"selesai {format_jam(v['selesai'])}{tunggu}")
            baris.append(f"     tag: {', '.join(v['tags'])} | tiket {rp(v['tiket'])} | parkir {rp(v['parkir'])} "
                         f"| minat {v['minat']:.2f}")
            baris.append(f"     alasan: {v['alasan']}")
        pl = h["pulang"]
        baris.append(f"  kembali ke {m['titik_awal']['nama']} {format_jam(pl['jam'])} "
                     f"(ruas: {pl['jarak_m'] / 1000:.1f} km, {pl['tempuh']} menit, {rp(pl['biaya'])})")

    s, g = r["ringkasan"], r["ga"]
    baris += [
        "\nRINGKASAN",
        f"  total biaya {rp(s['biaya'])} dari {rp(m['anggaran'])} (sisa {rp(s['sisa'])})",
        f"  total jarak {s['jarak_m'] / 1000:.1f} km | nilai minat V = {s['nilai']:.3f}",
        f"  destinasi per hari: {', '.join(map(str, s['per_hari']))} "
        f"(min {[h['minimum'] for h in r['hari']]}, maks M_d {[h['maksimum'] for h in r['hari']]})",
        "  F = (W={}, -U={}, V={:.3f}, -J={} m, -B={})".format(*r["fitness"]),
        f"  GA: {g['generasi']} generasi (berhenti karena {g['berhenti']}), {g['dekode']} dekode, "
        f"{g['detik']:.1f} detik; V sebelum pencarian lokal {g['nilai_sebelum_ls']:.3f}",
    ]
    if r["peringatan"]:
        baris.append("\nPERINGATAN")
        baris += [f"  - {w}" for w in r["peringatan"]]
    return "\n".join(baris)
