# Jakarta Trip Planner

Perencana rute wisata Jakarta multi-hari dengan Algoritma Genetika (GA). Pengguna mengisi waktu, anggaran,
rombongan, kendaraan, dan minat; sistem menyusun rute harian yang paling sesuai minat tanpa melanggar jam buka,
jam selesai, dan anggaran. Tersedia sebagai halaman web (dengan peta dan foto destinasi) dan sebagai perintah terminal.

Proyek mata kuliah Algoritma Genetika, Universitas Gadjah Mada. Implementasi mengikuti dokumen
**"Rancangan Sistem Perencana Wisata Jakarta (GA, Team OP)"**.

## Daftar isi

- [Menjalankan](#menjalankan)
- [Deploy](#deploy)
- [Halaman web](#halaman-web)
- [Cara kerja](#cara-kerja)
- [Data](#data)
- [Terminal](#terminal)
- [Evaluasi](#evaluasi)
- [Struktur folder](#struktur-folder)
- [Uji](#uji)
- [Lisensi dan rujukan](#lisensi-dan-rujukan)

## Menjalankan

Butuh Python 3.10 atau lebih baru. Aplikasi hanya memakai pustaka standar Python; `pytest` dipakai untuk uji.

```bash
pip install -r requirements.txt   # hanya pytest
python app.py                     # halaman web di http://127.0.0.1:8000
python -m pytest                  # uji unit
```

Halaman memuat peta [Leaflet](https://leafletjs.com), ubin OpenStreetMap, huruf Plus Jakarta Sans, dan foto destinasi
dari internet. Tanpa internet, rencana tetap bisa disusun, tetapi peta dan foto tidak tampil.

## Deploy

Server membaca variabel lingkungan `PORT` (diisi otomatis oleh platform) dan mendengarkan `0.0.0.0:PORT`.
Tidak ada tahap build atau dependensi yang perlu dipasang. Cek hidup tersedia di `GET /health`.

| Platform | Cara |
|---|---|
| Railway, Heroku, dan sejenisnya | otomatis memakai `Procfile` (`web: python app.py`) |
| Render | buat *Web Service*, kosongkan *Build Command*, isi *Start Command* dengan `python app.py` |

Satu pencarian memakai CPU beberapa detik. Batas atas parameter GA lewat API dijaga di `app.py` (`BATAS_GA`).

## Halaman web

| Bagian | Isi |
|---|---|
| Atur Perjalananmu | Enam bagian, sesuai tabel *Input pengguna* di rancangan: (1) lokasi awal, dengan pilihan populer Monas, Kota Tua, Ancol, TMII, dan opsi *Sekalian kunjungi tempat ini*, (2) jumlah hari, hari mulai, jam mulai dan selesai (bisa berbeda setiap hari), serta jumlah tempat paling sedikit dan paling banyak per hari, (3) jumlah dewasa, anak-anak, dan total anggaran, (4) transportasi, (5) preferensi tempat 0–1 per kategori, (6) destinasi wajib dikunjungi dan tempat yang dilewati. Isian yang keliru langsung ditandai sebelum dikirim |
| Jadwal Perjalananmu | Sesuai tabel *Keluaran*: Ringkasan Perjalanan (estimasi biaya dan sisa anggaran, total jarak, perkiraan waktu tempuh, jumlah destinasi per hari, nilai minat), catatan, Detail Jadwal Harian (jam berangkat, tiba, mulai, selesai, kembali; foto, kategori, tiket, parkir, skor minat, jam buka, dan alasan tiap destinasi; waktu, jarak, dan biaya tiap ruas), serta peta Rute Perjalanan. Tombol *Lihat Rute*, *Buat Ulang Jadwal* (susunan alternatif), dan *Simpan Jadwal* (cetak atau PDF). *Kunci destinasi ini* lalu *Buat Ulang Jadwal* menjalankan fitur simpan sebagian |
| Cari Inspirasi Tempat | Galeri foto 193 destinasi (12 tampil dulu, tombol *Lihat Semua 193 Destinasi*), bisa disaring per kategori dan dicari; tombol *Mulai dari sini*, *Wajib dikunjungi*, *Lewati* langsung mengisi form |

Navigasi atas berbahasa Inggris (*Plan Trip*, *Your Plan*, *Destinations*); isi halaman berbahasa Indonesia sehari-hari.
Jika pra-cek gagal, halaman menjelaskan kenapa dan apa yang bisa dicoba. Parameter GA (populasi, generasi,
seed, dan lainnya) tidak ditampilkan karena di rancangan termasuk *parameter pengembang*; nilainya ada di
`ga/algoritma.py` dan `ga/konfigurasi.py`.

API yang dipakai halaman: `GET /api/data` (kandidat, jenis tempat, moda, nilai bawaan) dan `POST /api/rencana`
(kamus masukan, lihat `ga/masukan.py`). Terminal dan web memakai kamus masukan dan modul keluaran yang sama.

## Cara kerja

Masalahnya adalah *Team Orienteering Problem with Time Windows* (TOPTW): satu rute per hari, berangkat dan kembali ke
titik awal, setiap tempat dikunjungi paling banyak sekali dan hanya saat buka, dan total biaya (tiket, transportasi,
parkir) tidak melebihi anggaran.

```
input -> validasi -> pra-cek 1-3 -> saring kandidat per hari -> pra-cek 4-5
      -> tabel waktu dan biaya menurut moda -> kapasitas M_d -> pra-cek 6-8
      -> GA (kromosom slot + dekoder) -> pencarian lokal -> rencana + peringatan + alasan
```

| Tahap | Isi |
|---|---|
| Kromosom | Matriks hari × slot. Baris hari *d* punya *M_d* slot berisi kandidat dari *C_d* atau kosong; satu kandidat tidak boleh muncul dua kali |
| Dekoder | Menelusuri slot berurutan sambil menghitung jam. Tempat yang tidak terjangkau, tutup sebelum kunjungan selesai, membuat terlambat pulang, atau melebihi anggaran dilewati, sehingga setiap rencana pasti layak |
| Fitness | Dibandingkan berurutan, F = (W, −U, V, −J, −B): tempat wajib yang masuk, kekurangan dari minimum per hari, nilai minat dengan faktor variasi 0,7, jarak total, biaya total |
| Kapasitas *M_d* | min(batas waktu, batas anggaran, jumlah kandidat, batas teknis 8, maksimum pengguna); batas atas yang sah |
| Operator | Populasi 100, turnamen 3, crossover per hari 0,8 dengan perbaikan, mutasi 0,05 per slot (empat jenis), elitisme 2 |
| Berhenti | 200 generasi, atau 100 generasi tanpa perbaikan; lalu pencarian lokal *first improvement* |
| Simpan sebagian | Tempat yang disimpan menjadi wajib dan terkunci di harinya; tidak diubah crossover, mutasi, maupun pencarian lokal |

Biaya ruas = ⌈meter × tarif × kendaraan / (km per liter × 1000)⌉, dengan parameter di `ga/konfigurasi.py`:
taksi online Rp5.000/km (4 orang per kendaraan, tanpa parkir); mobil pribadi bensin Rp10.000/L, 12 km/L
(4 orang, parkir Rp5.000); motor pribadi bensin Rp10.000/L, 40 km/L (2 orang, parkir Rp2.000).

## Data

Semua data ada di `data/`: `jsonAttraction.txt` (201 destinasi), `distanceMatrix.csv` (jarak, meter), dan
`durationMatrix.csv` (waktu tempuh, detik). Delapan destinasi dikecualikan karena salah geokode atau tanpa rute,
sehingga tersisa 193 kandidat.

**Titik awal** dipilih dari 193 kandidat itu, karena jarak dan waktu tempuh hanya tersedia antar tempat di dataset.
Titik awal tidak dihitung sebagai kunjungan, kecuali opsi *ikut dikunjungi* dinyalakan.

**Jam buka.** Semua destinasi punya field `opening_hours` dengan format periode Google Places. Asalnya dicatat di
`opening_hours.source`:

| `source` | Jumlah | Arti |
|---|---|---|
| `dataset` | 100 | asli dari dataset (Google Places, Mei–Juni 2020) |
| `web` | 36 | diisi tim November 2026 dari sumber daring untuk tempat itu; URL di `source_note` |
| `estimate` | 65 | diisi tim dengan jam umum jenis tempatnya |

Sistem memperlakukan semua jam buka sebagai jam yang pasti; asalnya tetap dicatat di data supaya bisa ditelusuri.

**Foto.** Setiap destinasi punya field `photo` = `{"url", "source", "credit", "page"}`:

| `source` | Kandidat | Arti |
|---|---|---|
| `dataset` | 99 | tautan `pictureSource` asli yang masih bisa dimuat; `credit` = nama situs |
| `wikimedia` | 42 | tautan asli mati, diganti foto Wikimedia Commons berlisensi bebas dari tempat yang sama |
| `none` | 52 | belum ada foto yang cocok; halaman menampilkan gambar cadangan |

Foto tidak disimpan di repositori; peramban memuatnya dari sumbernya dan kreditnya ditulis di bawah setiap foto.
Satu perbaikan data: lama kunjungan Monumen Patung Dirgantara bernilai 0 jam di dataset asli, diubah menjadi 0,2 jam.

## Terminal

```bash
python main.py --start "National Monument"
python main.py --start ID007 --days 3 --start-day senin --hours 09:00-17:00 \
  --adults 2 --children 1 --mode mobil --budget 1500000 --tags museum=1,history=0.5 \
  --must "Jakarta History Museum" --avoid ID106 --min-per-day 2 --max-per-day 5 --seed 42
```

| Opsi | Arti |
|---|---|
| `--start` (wajib), `--visit-start` | titik awal (ID seperti `ID007` atau nama persis); titik awal ikut dikunjungi |
| `--budget` `--days` `--start-day` | anggaran (Rp), jumlah hari, hari pertama (`minggu`..`sabtu` atau 0..6) |
| `--hours` | `09:00-17:00` untuk semua hari, atau per hari: `08:00-16:00,10:00-18:00` |
| `--adults` `--children` | jumlah dewasa dan anak |
| `--mode` | `taksi`, `mobil`, `motor` |
| `--tags` | bobot minat, mis. `museum=1,history=0.5`; kosong = semua jenis berbobot 1 |
| `--must` `--avoid` | destinasi wajib / dihindari (boleh diulang) |
| `--lock` | simpan sebagian, mis. `--lock "ID007@1"` (boleh diulang) |
| `--min-per-day` `--max-per-day` | minimum / maksimum tempat per hari |
| `--pop` `--gens` `--pc` `--pm` `--elite` `--tournament` `--stagnation` `--no-local-search` `--seed` | parameter pengembang GA |

Jenis tempat: `museum`, `history`, `art-and-culture`, `outdoors`, `kids-friendly`, `amusement-park`, `beach`,
`local-favorite`.

## Evaluasi

```bash
python eksperimen.py                     # 7 skenario x 30 benih (lama)
python eksperimen.py --runs 3 --gens 30  # versi cepat
python eksperimen.py --variasi 0.5,0.7,0.9 --scenario longgar-3hari   # sensitivitas faktor variasi
python eksperimen.py --optimum           # acuan optimum: 15 destinasi terdekat Monas, 2 hari
```

Pembanding: GA tanpa pencarian lokal, pencarian acak (20.000 kromosom), rakus (*greedy*), dan dekoder tanpa evolusi.
Semua memakai dekoder yang sama. Hasil dilaporkan sebagai median dan IQR dengan uji Wilcoxon berpasangan dan uji
Friedman (ditulis dengan pustaka standar). Acuan optimum memakai penelusuran lengkap dengan pemangkasan dan
melaporkan selisih (V optimum − V GA) / V optimum; hasilnya hanya berlaku untuk instans kecil.

## Struktur folder

```
app.py                 server web (http.server bawaan Python)
main.py                versi terminal
eksperimen.py          evaluasi: 30 benih, median/IQR, Wilcoxon, Friedman, acuan optimum
ga/
  konfigurasi.py       parameter pengembang: moda, tarif, faktor variasi, batas teknis, nama jenis tempat
  data.py              0. baca data, jam buka, foto, 8 destinasi dikecualikan
  masukan.py           1. kamus masukan (web dan terminal) -> TripInput dan GAConfig
  kapasitas.py         1-5. validasi, pra-cek 1-8, saring kandidat, tabel waktu/biaya, kapasitas M_d
  kromosom.py          6a. kromosom hari x slot, populasi awal
  fitness.py           6b. dekoder dan fitness leksikografis
  operators.py         6c. seleksi, crossover per hari dan perbaikan, mutasi, pencarian lokal
  algoritma.py         6. satu run GA
  keluaran.py          7. rencana: jadwal, ringkasan, peringatan, alasan
  pembanding.py        pembanding evaluasi dan acuan optimum instans kecil
web/
  index.html           struktur halaman
  style.css            tampilan
  app.js               form, galeri, jadwal, peta, simpan sebagian
data/                  destinasi, matriks jarak dan waktu tempuh
tests/test_ga.py       uji sesuai tabel "Uji perangkat lunak" di rancangan
Procfile               perintah menjalankan server saat deploy
```

## Uji

`python -m pytest` menjalankan uji untuk: kasus contoh dokumen (F sebelum dan sesudah pencarian lokal, varian kunjungi
titik awal), pra-cek 1–8, tiap aturan penyaringan, urutan fitness, moda untuk 1–5 orang dan tiket anak, aturan jam
buka, foto, kapasitas dan kelayakan pada 10.000 kromosom acak, operator, keterulangan, simpan sebagian, kamus masukan,
keluaran rencana, API web, perintah terminal, dan acuan optimum.

## Lisensi dan rujukan

Dataset dari [GA-pairwise-recommender-system](https://github.com/nnqomariyah/GA-pairwise-recommender-system)
(Halim, Qomariyah & Kazakov), berlisensi GPL-3.0, ditambah jam buka dan foto oleh tim. Karena itu proyek ini juga
berlisensi [GPL-3.0](LICENSE). Data tiket dan lama kunjungan berasal dari 2020, jadi bisa sudah berubah. Foto
Wikimedia Commons mengikuti lisensi masing-masing (tertera di `photo.credit`).

Qomariyah, N. N., & Kazakov, D. (2021). A genetic-based pairwise trip planner recommender system.
*Journal of Big Data, 8*, 77. https://doi.org/10.1186/s40537-021-00470-6

## Tim

- Azhar Maulana (24/533487/PA/22582)
- Kukuh Agus Hermawan (24/533395/PA/22573)
