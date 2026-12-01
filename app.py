"""
JAKARTA TRIP PLANNER - server web tanpa pustaka tambahan (http.server bawaan Python).

Lokal:
  python app.py                        buka http://127.0.0.1:8000 di peramban
  python app.py --port 9000 --no-browser
Deploy (Render, Railway, Docker, dll.):
  platform mengisi variabel lingkungan PORT; server lalu mendengarkan 0.0.0.0:PORT tanpa membuka peramban.
  HOST bisa diisi untuk mengganti alamat dengar.

Endpoint:
  GET  /               halaman (web/index.html, style.css, app.js, logo.png, favicon.png)
  GET  /health         cek hidup untuk platform deploy
  GET  /api/data       daftar kandidat destinasi, tag, moda, dan nilai bawaan form
  POST /api/rencana    kamus masukan (lihat ga/masukan.py) -> rencana (ga/keluaran.py),
                       atau pesan pra-cek / galat masukan dengan alasan dan saran

Parameter GA tidak diisi dari halaman karena termasuk parameter pengembang. API masih menerima
bagian "ga" untuk uji dan eksperimen, dengan batas atas supaya satu permintaan tetap cepat.
Halaman memuat Leaflet, ubin OpenStreetMap, huruf, dan foto dari internet.
"""
import argparse
import json
import os
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from ga.algoritma import run_ga
from ga.data import DIKECUALIKAN, load_dataset
from ga.kapasitas import PrecheckError, build_problem
from ga.keluaran import susun_rencana
from ga.konfigurasi import HARI, LABEL_TAG, MODA
from ga.masukan import config_dari_dict, trip_dari_dict

WEB_DIR = Path(__file__).resolve().parent / "web"
STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/logo.png": ("logo.png", "image/png"),
    "/favicon.png": ("favicon.png", "image/png"),
}
BATAS_BODY = 64 * 1024
BATAS_GA = {"populasi": 300, "generasi": 500}  # menjaga satu permintaan tetap selesai dalam hitungan detik

DATASET = load_dataset()


def judul(teks):
    """'seni dan budaya' -> 'Seni dan budaya' (huruf besar hanya di awal, seperti label di desain UI)."""
    return teks[:1].upper() + teks[1:]


def data_awal():
    """Isi GET /api/data: semua yang dibutuhkan form tanpa perlu memanggil server lagi."""
    kandidat = [d for d in DATASET.destinasi if d.name not in DIKECUALIKAN]
    return {
        "destinasi": [
            {
                "id": d.id, "nama": d.nama, "nama_asli": d.name, "tags": list(d.tags), "lat": d.lat, "lng": d.lng,
                "tiket": d.ticket, "durasi": round(d.visit_hours * 60), "foto": d.photo, "foto_kredit": d.photo_credit,
                "jam": list(d.opening) if d.opening else None,
                "jam_dasar": d.opening_basis, "jam_sumber": d.opening_source,
            }
            for d in kandidat
        ],
        "tag": [{"kode": k, "label": judul(v), "jumlah": sum(k in d.tags for d in kandidat)} for k, v in LABEL_TAG.items()],
        "moda": [
            {"kode": k, "nama": m.nama, "kapasitas": m.kapasitas, "parkir": m.parkir,
             "per_km": round(m.bensin_rp_per_liter / m.km_per_liter)}
            for k, m in MODA.items()
        ],
        "hari": HARI,
        "bawaan": {
            "titik_awal": "ID007", "anggaran": 1_000_000, "hari": 2, "hari_mulai": "senin",
            "jam": ["09:00", "17:00"], "dewasa": 2, "anak": 0, "moda": "taksi",
        },
    }


def susun(data):
    """Kamus masukan -> (status HTTP, kamus jawaban)."""
    ga = data.get("ga") or {}
    for kunci, batas in BATAS_GA.items():
        if int(ga.get(kunci, 0) or 0) > batas:
            return HTTPStatus.BAD_REQUEST, {"ok": False, "jenis": "masukan",
                                            "alasan": f"{kunci} paling banyak {batas} untuk UI web"}
    try:
        trip = trip_dari_dict(data, DATASET)
        config = config_dari_dict(data)
        problem = build_problem(DATASET, trip)
    except PrecheckError as e:
        return HTTPStatus.OK, {"ok": False, "jenis": "pracek", "nomor": e.nomor, "alasan": e.alasan, "saran": e.saran}
    except (ValueError, TypeError) as e:
        return HTTPStatus.OK, {"ok": False, "jenis": "masukan", "alasan": str(e)}
    return HTTPStatus.OK, {"ok": True, "rencana": susun_rencana(problem, run_ga(problem, config))}


class Handler(BaseHTTPRequestHandler):
    server_version = "JakartaTripPlanner/1.0"

    def _kirim(self, status, isi, jenis):
        self.send_response(status)
        self.send_header("Content-Type", jenis)
        self.send_header("Content-Length", str(len(isi)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(isi)

    def _json(self, status, obj):
        self._kirim(status, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/health":
            return self._json(HTTPStatus.OK, {"ok": True})
        if path == "/api/data":
            return self._json(HTTPStatus.OK, data_awal())
        if path in STATIC:
            nama, jenis = STATIC[path]
            return self._kirim(HTTPStatus.OK, (WEB_DIR / nama).read_bytes(), jenis)
        self._json(HTTPStatus.NOT_FOUND, {"ok": False, "alasan": "tidak ditemukan"})

    def do_POST(self):
        if self.path != "/api/rencana":
            return self._json(HTTPStatus.NOT_FOUND, {"ok": False, "alasan": "tidak ditemukan"})
        panjang = int(self.headers.get("Content-Length") or 0)
        if not 0 < panjang <= BATAS_BODY:
            return self._tolak("isi permintaan kosong atau terlalu besar")
        try:
            data = json.loads(self.rfile.read(panjang))
        except json.JSONDecodeError:
            return self._tolak("JSON tidak valid")
        if not isinstance(data, dict):
            return self._tolak("masukan harus objek JSON")
        self._json(*susun(data))

    def _tolak(self, alasan):
        self._json(HTTPStatus.BAD_REQUEST, {"ok": False, "jenis": "masukan", "alasan": alasan})

    def log_message(self, fmt, *args):
        print(f"{self.address_string()} {fmt % args}")


def main():
    di_platform = "PORT" in os.environ  # platform deploy selalu mengisi PORT
    ap = argparse.ArgumentParser(description="Jakarta Trip Planner - server web")
    ap.add_argument("--host", default=os.environ.get("HOST", "0.0.0.0" if di_platform else "127.0.0.1"))
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8000)))
    ap.add_argument("--no-browser", action="store_true", help="jangan buka peramban otomatis")
    a = ap.parse_args()
    server = ThreadingHTTPServer((a.host, a.port), Handler)
    url = f"http://{'127.0.0.1' if a.host == '0.0.0.0' else a.host}:{a.port}"
    print(f"Jakarta Trip Planner berjalan di {url}  (Ctrl+C untuk berhenti)", flush=True)
    if not (a.no_browser or di_platform):
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
