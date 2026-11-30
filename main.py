"""
JAKARTA TRIP PLANNER - versi terminal: menyusun satu rencana. Untuk UI web: python app.py

  python main.py --start "National Monument"
  python main.py --start ID007 --days 3 --start-day senin --hours 09:00-17:00 \
      --adults 2 --children 1 --mode mobil --budget 1500000 --tags museum=1,history=0.5 \
      --must "Jakarta History Museum" --avoid ID106 --min-per-day 2 --max-per-day 5 --seed 42

  --hours   satu rentang untuk semua hari, atau satu rentang per hari dipisah koma:
            --hours 08:00-16:00,10:00-18:00,09:00-17:00
  --must / --avoid / --lock boleh diulang. --lock "ID007@1" = simpan Monas di hari 1 (wajib dan terkunci;
            urutan --lock untuk hari yang sama = urutan kunjungan).
Opsi GA: --pop --gens --pc --pm --elite --tournament --stagnation --no-local-search
"""
import argparse
import sys

from ga.algoritma import run_ga
from ga.data import load_dataset
from ga.kapasitas import PrecheckError, build_problem
from ga.keluaran import cetak_rencana, rp, susun_rencana
from ga.konfigurasi import HARI, MODA
from ga.masukan import config_dari_dict, parse_tags, trip_dari_dict


def args_ke_dict(a):
    """Opsi terminal -> kamus masukan yang sama dengan yang dikirim UI web."""
    jam = [part.split("-") for part in filter(None, (p.strip() for p in a.hours.split(",")))]
    kunci = []
    for item in a.lock:
        nama, _, hari = item.rpartition("@")
        if not nama or not hari.isdigit():
            raise ValueError(f"--lock '{item}' harus berbentuk NAMA_ATAU_ID@HARI")
        kunci.append([nama, int(hari)])
    return {
        "titik_awal": a.start, "kunjungi_titik_awal": a.visit_start,
        "anggaran": a.budget, "hari": a.days, "hari_mulai": a.start_day,
        "jam": jam[0] if len(jam) == 1 else jam,
        "dewasa": a.adults, "anak": a.children, "moda": a.mode, "minat": parse_tags(a.tags),
        "wajib": a.must, "hindari": a.avoid, "kunci": kunci,
        "min_per_hari": a.min_per_day, "maks_per_hari": a.max_per_day,
        "ga": {"seed": a.seed, "populasi": a.pop, "generasi": a.gens, "pc": a.pc, "pm": a.pm, "elit": a.elite,
               "turnamen": a.tournament, "stagnasi": a.stagnation, "pencarian_lokal": not a.no_local_search},
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="Jakarta Trip Planner - perencana wisata dengan GA (TOPTW)")
    ap.add_argument("--start", required=True, help="titik awal: ID (mis. ID007) atau nama persis")
    ap.add_argument("--visit-start", action="store_true", help="titik awal juga boleh dikunjungi")
    ap.add_argument("--budget", type=int, default=1_000_000, help="anggaran total (Rp)")
    ap.add_argument("--days", type=int, default=5, help="jumlah hari")
    ap.add_argument("--start-day", default="senin", help="hari pertama: minggu..sabtu atau 0..6")
    ap.add_argument("--hours", default="09:00-17:00", help="jam mulai-selesai, satu untuk semua hari atau per hari")
    ap.add_argument("--adults", type=int, default=2)
    ap.add_argument("--children", type=int, default=0)
    ap.add_argument("--mode", default="taksi", choices=sorted(MODA))
    ap.add_argument("--tags", default="", help="bobot minat, mis. museum=1,history=0.5 (kosong = semua tag 1)")
    ap.add_argument("--must", action="append", default=[], help="destinasi wajib (boleh diulang)")
    ap.add_argument("--avoid", action="append", default=[], help="destinasi dihindari (boleh diulang)")
    ap.add_argument("--lock", action="append", default=[], help="simpan sebagian: NAMA_ATAU_ID@HARI")
    ap.add_argument("--min-per-day", type=int)
    ap.add_argument("--max-per-day", type=int)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--pop", type=int, default=100)
    ap.add_argument("--gens", type=int, default=200)
    ap.add_argument("--pc", type=float, default=0.8)
    ap.add_argument("--pm", type=float, default=0.05)
    ap.add_argument("--elite", type=int, default=2)
    ap.add_argument("--tournament", type=int, default=3)
    ap.add_argument("--stagnation", type=int, default=100)
    ap.add_argument("--no-local-search", action="store_true")
    a = ap.parse_args(argv)

    ds = load_dataset()
    try:
        data = args_ke_dict(a)
        trip = trip_dari_dict(data, ds)
        config = config_dari_dict(data)
        problem = build_problem(ds, trip)
    except PrecheckError as e:
        print(f"Pra-cek {e.nomor} gagal: {e.alasan}\nSaran: {e.saran}")
        return 2
    except ValueError as e:
        print(e)
        return 2

    print(f"Anggaran {rp(trip.budget)} | {trip.days} hari mulai {HARI[trip.start_day].capitalize()} | "
          f"{trip.adults} dewasa, {trip.children} anak | {problem.n} kandidat | slot per hari {problem.M}")
    print(cetak_rencana(susun_rencana(problem, run_ga(problem, config))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
