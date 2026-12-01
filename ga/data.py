"""
LANGKAH 0 - DATA
Data dari repositori GA-pairwise-recommender-system (Qomariyah & Kazakov, 2021), ditambah jam buka, foto,
dan nama tampil berbahasa Indonesia (field "name_id", mengikuti nama di Google Maps) oleh tim:
  jsonAttraction.txt  201 destinasi Jabodetabek: HTM Rp/orang, lama kunjungan (jam), tag, koordinat,
                      dan jam buka per hari pada field opening_hours (format periode Google Places).
                      Semua tempat dicek ulang di Google Maps pada 1 Desember 2026. Tiap opening_hours punya
                      field "source" (angka = jumlah dari 148 kandidat):
                        "gmaps"     128, jam mingguan di Google Maps saat dicek
                        "web"       11, dari artikel atau situs resmi untuk tempat itu (Google Maps tidak mencantumkan)
                        "dataset"   9, asli dari dataset (Google Places, Mei-Juni 2020); Google Maps kini tidak
                                    mencantumkan jam, tempatnya masih terdaftar
                        "none"      tanpa jam yang bisa dipastikan; tempat ini selalu masuk DIKECUALIKAN
                      dan "source_note" berisi nama tempat di Google Maps atau URL sumber.
                      Field "photo" berisi foto tiap tempat: {"url", "source", "credit", "page"}, dengan source
                        "dataset"    pictureSource asli yang masih bisa dimuat (79 kandidat)
                        "wikimedia"  berlisensi bebas dari Wikimedia Commons (36 kandidat)
                        "web"        dari halaman situs resmi atau media, lolos uji hotlink (22 kandidat)
                        "arsip"      pictureSource asli yang sudah mati, dari salinan Internet Archive (11 kandidat)
  distanceMatrix.csv  jarak antardestinasi dalam meter  (-1 = tidak ada rute)
  durationMatrix.csv  waktu tempuh antardestinasi dalam detik  (-1 = tidak ada rute)

Jam buka dibaca menjadi tuple 7 hari (0 = Minggu ... 6 = Sabtu), tiap hari berisi (buka, tutup)
dalam menit sejak 00.00, atau None jika tutup. Tempat tanpa data -> opening = None (dianggap buka
sepanjang hari dan ditandai di keluaran); aturan ini tetap ada meski semua kandidat kini punya jam buka.
"""
import csv
import json
from dataclasses import dataclass
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

# Hasil audit data (cek Google Maps 1 Desember 2026): destinasi ini tidak dipakai sebagai kandidat GA.
SALAH_GEOKODE = "jarak > 100 km ke hampir semua destinasi (salah geokode)"
TUTUP_PERMANEN = "tutup permanen menurut Google Maps (Desember 2026)"
TUTUP_SEMENTARA = "tutup sementara menurut Google Maps (Desember 2026)"
TIDAK_TERDAFTAR = "tidak lagi terdaftar di Google Maps (Desember 2026)"
TANPA_JAM = "jam buka tidak tercantum di Google Maps maupun sumber resmi"
DIKECUALIKAN = {
    "East Java Pavilion": SALAH_GEOKODE,
    "Merdeka Palace": SALAH_GEOKODE,
    "Museum of East Timor": SALAH_GEOKODE,
    "National History Museum": SALAH_GEOKODE,
    "Pasar Seni": SALAH_GEOKODE,
    "Sangga Buana": SALAH_GEOKODE,
    "Sarmiento Parakantja Timber": SALAH_GEOKODE,
    "Nofri kasur": "tidak punya rute ke destinasi lain (semua sel -1)",
    "IMAGISPACE": TUTUP_PERMANEN,
    "Museum Olahraga TMII": TUTUP_PERMANEN,
    "Museum Telekomunikasi": TUTUP_PERMANEN,
    "Taman Buaya Tanjung Pasir": TUTUP_PERMANEN,
    "Taman Puring Market": TUTUP_PERMANEN,
    "Taman Ria Atmaja": TUTUP_PERMANEN,
    "UI Park": TUTUP_PERMANEN,
    "Waterbom Pantai Indah Kapuk": TUTUP_PERMANEN,
    "Akili Museum of Art": TUTUP_SEMENTARA,
    "Basoeki Abdullah Museum": TUTUP_SEMENTARA,
    "Danau Hutan Kota Kemayoran": TUTUP_SEMENTARA,
    "National Gallery of Indonesia": TUTUP_SEMENTARA,
    "Theater Garuda Taman Bhinneka Tunggal Ika": TUTUP_SEMENTARA,
    "Aqua Fun": TIDAK_TERDAFTAR,
    "Depok Fantasi Waterpark - Aladdin": TIDAK_TERDAFTAR,
    "Dunia Serangga": TIDAK_TERDAFTAR,
    "JPG MTB PARK (MTB MEETING POINT) Jalur Pipa Gas MTB Community": TIDAK_TERDAFTAR,
    "Kosan Muslimah Taman Cempaka": TIDAK_TERDAFTAR,
    "Museum Reksa Artha": TIDAK_TERDAFTAR,
    "SS Waterpark TMII": TIDAK_TERDAFTAR,
    "Taman Maju Bersama": TIDAK_TERDAFTAR,
    "Air Mancur Waduk Grogol": TANPA_JAM,
    "Al-Bina Mosque": TANPA_JAM,
    "Cibubur Park": TANPA_JAM,
    "Danau Sunter Barat": TANPA_JAM,
    "HUTAN KOTA WADUK CINCIN": TANPA_JAM,
    "Jalan Gedung Kesenian": TANPA_JAM,
    "Jalan Jaksa": TANPA_JAM,
    "Marunda Beach": TANPA_JAM,
    "Mausoleum OG Khouw": TANPA_JAM,
    "Musholla Pasar Malam CNI": TANPA_JAM,
    "Pelabuhan Perikanan Samudera Nizam Zachman": TANPA_JAM,
    "Port of Tanjung Priok": TANPA_JAM,
    "Pulau Bidadari": TANPA_JAM,
    "Setu Pedongkelan": TANPA_JAM,
    "Sion Church": TANPA_JAM,
    "Situ Gede Tangerang": TANPA_JAM,
    "Situ Pamulang": TANPA_JAM,
    "Taman O": TANPA_JAM,
    "Taman Potret": TANPA_JAM,
    "Taman Spatodhea": TANPA_JAM,
    "Travel Mangroove Forests": TANPA_JAM,
    "Waduk Pluit": TANPA_JAM,
    "Waduk Setia Budi Timur": TANPA_JAM,
    "Pesona Aquarium Kebagusan": "toko ikan hias tanpa foto tempat yang bisa ditampilkan",
}

SEHARIAN = (0, 1440)


@dataclass(frozen=True)
class Destinasi:
    id: str  # ID001, ID002, ... sesuai urutan berkas
    index: int
    name: str
    lat: float
    lng: float
    tags: tuple
    ticket: int  # harga tiket masuk dewasa, Rp per orang
    visit_hours: float  # lama kunjungan, jam
    opening: tuple = None  # 7 hari: (buka, tutup) dalam menit atau None = tutup; opening None = tanpa data
    ticket_child: int = None  # kosong -> memakai harga dewasa
    opening_basis: str = None  # asal jam buka: "gmaps" | "web" | "dataset" | None (tanpa data)
    opening_source: str = ""  # keterangan asal jam buka (nama di Google Maps atau URL sumber)
    photo: str = ""  # URL foto; kosong = belum ada foto (UI memakai gambar cadangan)
    photo_source: str = ""  # "dataset" | "wikimedia" | "web" | "arsip" | "none"
    photo_credit: str = ""  # nama situs atau fotografer + lisensi
    nama: str = ""  # nama tampil berbahasa Indonesia (field name_id); kosong -> sama dengan name

    def jam_buka(self, hari_kalender):
        """(buka, tutup) dalam menit pada hari kalender (0 = Minggu), atau None jika tutup."""
        if self.opening is None:
            return SEHARIAN
        return self.opening[hari_kalender]

    @property
    def punya_jam_buka(self):
        return self.opening is not None

    @property
    def tiket_anak(self):
        return self.ticket if self.ticket_child is None else self.ticket_child


@dataclass
class Dataset:
    destinasi: list
    distance_m: list  # matriks n x n, baris = asal, kolom = tujuan
    duration_s: list


def _angka(nilai, nama, baris):
    try:
        x = float(nilai)
    except (TypeError, ValueError):
        raise ValueError(f"destinasi ke-{baris}: {nama} '{nilai}' bukan angka") from None
    if x < 0:
        raise ValueError(f"destinasi ke-{baris}: {nama} tidak boleh negatif")
    return x


def _menit(hhmm):
    return int(hhmm[:2]) * 60 + int(hhmm[2:])


def parse_jam_buka(opening_hours):
    """
    Aturan membaca jam buka:
      - tidak ada data                          -> None (dianggap buka sepanjang hari)
      - satu periode tanpa jam tutup            -> buka 24 jam setiap hari
      - periode dengan tutup di hari yang sama  -> (buka, tutup)
      - tutup jatuh di hari berikutnya          -> (buka, 1440)
      - tidak ada periode pada suatu hari       -> hari itu tutup (None)
      - lebih dari satu periode di hari sama    -> dipakai periode terpanjang
    """
    if not opening_hours or not opening_hours.get("periods"):
        return None
    periods = opening_hours["periods"]
    if len(periods) == 1 and "close" not in periods[0]:
        return tuple(SEHARIAN for _ in range(7))
    hari = [None] * 7
    for p in periods:
        d = p["open"]["day"]
        buka = _menit(p["open"]["time"])
        if "close" not in p or p["close"]["day"] != d:
            tutup = 1440
        else:
            tutup = _menit(p["close"]["time"])
        if tutup <= buka:
            continue
        if hari[d] is None or tutup - buka > hari[d][1] - hari[d][0]:
            hari[d] = (buka, tutup)
    return tuple(hari)


def url_foto(url, lebar=500):
    """
    Rapikan URL foto dari dataset supaya bisa dimuat peramban:
      - URL tanpa skema (mis. "jejakpiknik.com/...")        -> diberi "https://"
      - berkas asli Wikimedia Commons (bisa beberapa MB)    -> thumbnail selebar `lebar` piksel
    Foto yang tetap gagal dimuat diganti tampilan cadangan di UI.
    """
    url = (url or "").strip()
    if not url:
        return ""
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    awalan = "https://upload.wikimedia.org/wikipedia/commons/"
    if url.startswith(awalan + "thumb/"):
        jalur, _, berkas = url.rpartition("/")
        return f"{jalur}/{lebar}px-{berkas.split('px-', 1)[-1]}"
    if url.startswith(awalan):
        jalur = url[len(awalan):]
        return f"{awalan}thumb/{jalur}/{lebar}px-{jalur.rsplit('/', 1)[-1]}"
    return url


def parse_destinasi(text):
    places = json.loads(text).get("places")
    if not isinstance(places, list):
        raise ValueError('berkas destinasi tidak punya field "places"')
    hasil = []
    for i, p in enumerate(places):
        name = p.get("name", "")
        tags = p.get("tags") or []
        if not name or not tags:
            raise ValueError(f"destinasi ke-{i + 1}: nama atau tag kosong")
        loc = p["geometry"]["location"]
        anak = p.get("ticketPriceChild")
        jam = p.get("opening_hours") or {}
        foto = p.get("photo") or {"url": url_foto(p.get("pictureSource")), "source": "dataset"}
        opening = parse_jam_buka(jam)
        hasil.append(
            Destinasi(
                id=f"ID{i + 1:03d}",
                index=i,
                name=name,
                lat=float(loc["lat"]),
                lng=float(loc["lng"]),
                tags=tuple(tags),
                ticket=int(_angka(p.get("ticketPrice"), "harga tiket", i + 1)),
                visit_hours=_angka(p.get("visitDuration"), "lama kunjungan", i + 1),
                opening=opening,
                ticket_child=None if anak in (None, "") else int(_angka(anak, "tiket anak", i + 1)),
                opening_basis=jam.get("source", "dataset") if opening else None,
                opening_source=jam.get("source_note", "") if opening else "",
                photo=foto.get("url", ""),
                photo_source=foto.get("source", "none"),
                photo_credit=foto.get("credit", ""),
                nama=p.get("name_id") or name,
            )
        )
    return hasil


def parse_matriks(text):
    """Matriks: header `origin,<nama...>`, lalu satu baris per asal."""
    rows = [r for r in csv.reader(text.splitlines()) if r]
    labels = rows[0][1:]
    n = len(labels)
    if len(rows) - 1 != n:
        raise ValueError(f"matriks tidak persegi: {len(rows) - 1} baris, {n} kolom")
    cells = [[int(v) for v in row[1 : n + 1]] for row in rows[1:]]
    return labels, cells


def build_dataset(attractions_text, distance_text, duration_text):
    """
    Menggabungkan destinasi dan kedua matriks. Matriks dicocokkan berdasarkan NAMA (koma dibuang),
    karena urutan barisnya berbeda dengan urutan destinasi (ada label tambahan "Jakarta").
    """
    destinasi = parse_destinasi(attractions_text)

    def urutkan(text):
        labels, cells = parse_matriks(text)
        pos = {name: i for i, name in enumerate(labels)}
        try:
            idx = [pos[d.name.replace(",", "")] for d in destinasi]
        except KeyError as e:
            raise ValueError(f"{e} tidak ada di matriks") from None
        return [[cells[r][c] for c in idx] for r in idx]

    return Dataset(destinasi, urutkan(distance_text), urutkan(duration_text))


def load_dataset(folder=DATA_DIR):
    folder = Path(folder)

    def read(name):
        return (folder / name).read_text(encoding="utf-8")

    return build_dataset(read("jsonAttraction.txt"), read("distanceMatrix.csv"), read("durationMatrix.csv"))


def cari_destinasi(dataset, kunci):
    """Cari destinasi dengan ID (ID007), nama dataset, atau nama tampil (huruf besar/kecil diabaikan)."""
    k = str(kunci).strip().lower()
    for d in dataset.destinasi:
        if k in (d.id.lower(), d.name.lower(), d.nama.lower()):
            return d
    raise ValueError(f"destinasi '{kunci}' tidak ditemukan (pakai ID seperti ID007 atau nama persis)")
