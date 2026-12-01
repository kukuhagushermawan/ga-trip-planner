# Jakarta Trip Planner

Perencana rute wisata Jakarta multi-hari dengan Algoritma Genetika (GA). Pengguna mengisi waktu, anggaran,
rombongan, kendaraan, dan minat; sistem menyusun rute harian yang paling sesuai minat tanpa melanggar jam buka,
jam selesai, dan anggaran. Tersedia sebagai halaman web (dengan peta dan foto destinasi) dan sebagai perintah terminal.

Proyek mata kuliah Algoritma Genetika, Universitas Gadjah Mada.

## Daftar isi

- [Menjalankan](#menjalankan)
- [Deploy](#deploy)
- [Halaman web](#halaman-web)
- [Cara kerja](#cara-kerja)
- [Data](#data)
- [Terminal](#terminal)
- [Evaluasi](#evaluasi)
- [Hyperparameter tuning](#hyperparameter-tuning)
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

Halaman memuat peta [Leaflet](https://leafletjs.com), ubin OpenStreetMap, huruf Outfit dan Plus Jakarta Sans, dan foto destinasi
dari internet. Tanpa internet, rencana tetap bisa disusun, tetapi peta dan foto tidak tampil.

## Deploy

Server membaca variabel lingkungan `PORT` (diisi otomatis oleh platform) dan mendengarkan `0.0.0.0:PORT`.
Tidak ada tahap build atau dependensi yang perlu dipasang. Cek hidup tersedia di `GET /health`.

| Platform | Cara |
|---|---|
| Railway, Heroku, dan sejenisnya | otomatis memakai `Procfile` (`web: python app.py`) |
| Render | buat *Web Service*, kosongkan *Build Command*, isi *Start Command* dengan `python app.py` |
| Vercel | `vercel deploy --prod`; `vercel.json` menjalankan `api/index.py` sebagai fungsi Python untuk semua jalur |

Satu pencarian memakai CPU beberapa detik. Batas atas parameter GA lewat API dijaga di `app.py` (`BATAS_GA`).

## Halaman web

Satu halaman dengan dua tampilan. Menu atas: *Rencana*, *Jadwal*, *Daftar tempat*, *Cara pakai*.

| Bagian | Isi |
|---|---|
| Rencana | Kartu *Atur perjalananmu* dengan enam baris: (1) tempat berangkat, dengan pilihan cepat Monas, Kota Tua, Ancol, *Pilih di peta*, dan opsi *Sekalian kunjungi tempat ini*; (2) berapa hari, mulai hari, jam mulai dan selesai, plus tautan *Atur jam tiap hari dan jumlah tempat* untuk jam berbeda per hari serta jumlah tempat paling sedikit dan paling banyak per hari; (3) dewasa, anak-anak, anggaran total; (4) taksi, mobil, atau motor beserta tarif per km; (5) minat 0–1 per kategori; (6) tempat yang harus dikunjungi dan yang ingin dilewati. Isian yang keliru ditandai sebelum dikirim, dan alasan pra-cek tampil di atas tombol *Buat jadwal* |
| Cari inspirasi tempat | Kartu foto semua kandidat (8 tampil dulu), bisa disaring per kategori dan dicari. Klik kartu untuk melihat foto utuh, tiket, lama kunjungan, jam buka seminggu, dan kredit foto |
| Cara pakai | Empat langkah singkat cara memakai halaman |
| Jadwal (*Hasil Rekomendasi*) | Ringkasan: jumlah tempat, lama perjalanan, jarak total, biaya, sisa anggaran. Tab per hari berisi tabel Waktu, Tempat, Lama, Tiket, Perjalanan ke sini; tiap tempat punya foto, jam buka, skor minat, alasan, parkir, dan catatan jika tiba sebelum buka. Baris *Berangkat dari* dan *Kembali ke*, lalu total per hari. Kartu *Rute hari N* (peta Leaflet) dan *Sudah cocok?* dengan *Simpan jadwal (PDF)*, *Ubah isian*, *Buat jadwal lain*. *Kunci tempat ini* lalu *Buat jadwal lain* menjalankan fitur simpan sebagian. *Detail perhitungan* berisi grafik konvergensi dan F |

Tampilan mengikuti desain UI tim di Figma (latar biru, kartu kertas dengan sudut terlipat, tombol utama oranye); logo ada di
`web/logo.png`. Parameter GA (populasi, generasi, seed, dan lainnya) tidak ditampilkan karena termasuk *parameter
pengembang*; nilainya ada di `ga/algoritma.py` dan `ga/konfigurasi.py`.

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
`durationMatrix.csv` (waktu tempuh, detik). Semua tempat dicek ulang di Google Maps pada 1 Desember 2026.
53 destinasi dikecualikan (daftar dan alasannya di `DIKECUALIKAN`, `ga/data.py`), sehingga tersisa **148 kandidat**:

| Alasan dikecualikan | Jumlah |
|---|---|
| salah geokode (jarak > 100 km ke hampir semua tempat) atau tanpa rute | 8 |
| tutup permanen menurut Google Maps | 8 |
| tutup sementara menurut Google Maps | 5 |
| tidak lagi terdaftar di Google Maps | 8 |
| jam buka tidak tercantum di Google Maps maupun sumber resmi | 23 |
| toko ikan hias tanpa foto tempat yang bisa ditampilkan | 1 |

**Titik awal** dipilih dari 148 kandidat itu, karena jarak dan waktu tempuh hanya tersedia antar tempat di dataset.
Titik awal tidak dihitung sebagai kunjungan, kecuali opsi *ikut dikunjungi* dinyalakan.

**Nama tampil.** Field `name_id` berisi nama berbahasa Indonesia sesuai Google Maps (mis. *Museum Nasional*,
*Museum Sejarah Jakarta*); nama asli dataset tetap di `name` dan tetap bisa dipakai di terminal.

**Jam buka.** Field `opening_hours` memakai format periode Google Places. Asalnya dicatat di `opening_hours.source`
dan `source_note` (nama tempat di Google Maps atau URL sumber). Tidak ada lagi jam perkiraan:

| `source` | Kandidat | Arti |
|---|---|---|
| `gmaps` | 128 | jam mingguan di Google Maps saat dicek (Desember 2026) |
| `web` | 11 | Google Maps tidak mencantumkan jam; diambil dari artikel atau situs resmi tempat itu (URL di `source_note`) |
| `dataset` | 9 | Google Maps kini tidak mencantumkan jam; tempatnya masih terdaftar, jam dari dataset asli (Google Places 2020) |

Jika satu hari punya dua sesi (mis. 08.00–12.00 dan 13.00–15.30), sistem memakai sesi terpanjang.

**Foto.** Setiap kandidat punya foto (`photo` = `{"url", "source", "credit", "page"}`), dan semuanya sudah dicek
tampil di peramban:

| `source` | Kandidat | Arti |
|---|---|---|
| `dataset` | 79 | tautan `pictureSource` asli yang masih bisa dimuat; `credit` = nama situs |
| `wikimedia` | 36 | foto Wikimedia Commons berlisensi bebas dari tempat yang sama |
| `web` | 22 | foto dari situs resmi, pemerintah, atau media; `page` = halaman sumbernya |
| `arsip` | 11 | tautan `pictureSource` asli yang sudah mati, dimuat dari salinan Internet Archive |

Foto tidak disimpan di repositori; peramban memuatnya dari sumbernya dan kreditnya ditulis di detail tiap tempat.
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

Pembanding: GA tanpa pencarian lokal, pencarian acak (20.000 kromosom), rakus (*greedy*), dekoder tanpa evolusi, dan
`ga_tuned` (konfigurasi terbaik hasil tuning, jika `hasil_tuning_terbaik.json` ada). Semua memakai dekoder dan anggaran
dekode yang sama. Hasil dilaporkan sebagai median dan IQR dengan uji Wilcoxon berpasangan (GA vs tiap pembanding,
ditambah *default vs tuned*) dan uji Friedman (ditulis dengan pustaka standar). Acuan optimum memakai penelusuran
lengkap dengan pemangkasan dan melaporkan selisih (V optimum − V GA) / V optimum; hasilnya hanya berlaku untuk
instans kecil.

## Hyperparameter tuning

```bash
python tuning.py                  # 60 konfigurasi x 3 skenario x 5 benih = 900 jalan, paralel di semua inti CPU
python tuning.py --ringkas-saja   # meringkas ulang hasil_tuning.csv tanpa menjalankan GA lagi
```

- Skenario tuning terpisah dari skenario evaluasi (Kota Tua 2 hari, TMII 1 hari dengan anak, Ancol 3 hari naik motor),
  dengan benih 101–105. Evaluasi tetap memakai benih 1–30.
- *Random search* 60 konfigurasi (konfigurasi ke-0 = nilai bawaan). Yang diacak: populasi
  (20–200), peluang crossover (0,5–1), peluang mutasi (0,01–0,2), jumlah elit (0–5), ukuran turnamen (2–7), dan
  faktor variasi (0,5–0,9).
- Generasi = 20.000 dekode ÷ populasi, supaya setiap konfigurasi mendapat anggaran yang sama.
- V setiap rencana dinilai ulang dengan faktor variasi acuan 0,7, supaya konfigurasi dengan faktor variasi besar tidak
  otomatis tampak lebih baik.
- Konfigurasi terbaik dipilih dari median V. Median dihitung per skenario, lalu dirata-rata.

Keluaran untuk tabel laporan: `hasil_tuning.csv` (900 jalan), `hasil_tuning_ringkas.csv` (60 konfigurasi, urut dari
terbaik), dan `hasil_tuning_terbaik.json` (dibaca `eksperimen.py` untuk metode `ga_tuned`).

Hasil saat ini: konfigurasi terbaik populasi 150, generasi 133, crossover 0,97, mutasi 0,026, elit 1, turnamen 3,
faktor variasi 0,55 (rata-rata median V 4,961). Konfigurasi bawaan ada di peringkat 19 dengan 4,901.

## Struktur folder

```
app.py                 server web (http.server bawaan Python)
main.py                versi terminal
eksperimen.py          evaluasi: 30 benih, median/IQR, Wilcoxon, Friedman, acuan optimum, default vs tuned
tuning.py              hyperparameter tuning: random search 60 konfigurasi, benih 101-105
ga/
  konfigurasi.py       parameter pengembang: moda, tarif, faktor variasi, batas teknis, nama jenis tempat
  data.py              0. baca data, jam buka, foto, nama tampil, 53 destinasi dikecualikan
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
  logo.png, favicon.png  logo Jakarta Trip Planner
data/                  destinasi, matriks jarak dan waktu tempuh
tests/test_ga.py       uji unit
Procfile               perintah menjalankan server saat deploy
vercel.json, api/      konfigurasi dan titik masuk deploy Vercel
hasil_tuning*.csv/json  hasil hyperparameter tuning untuk tabel laporan
```

## Uji

`python -m pytest` menjalankan uji untuk: kasus contoh (F sebelum dan sesudah pencarian lokal, varian kunjungi
titik awal), pra-cek 1–8, tiap aturan penyaringan, urutan fitness, moda untuk 1–5 orang dan tiket anak, aturan jam
buka, foto, kapasitas dan kelayakan pada 10.000 kromosom acak, operator, keterulangan, simpan sebagian, kamus masukan,
keluaran rencana, API web, perintah terminal, acuan optimum, faktor variasi, tuning, dan metode `ga_tuned`.

## Lisensi dan rujukan

Dataset dari [GA-pairwise-recommender-system](https://github.com/nnqomariyah/GA-pairwise-recommender-system)
(Halim, Qomariyah & Kazakov), berlisensi GPL-3.0, ditambah jam buka, foto, dan nama tampil oleh tim. Karena itu proyek ini juga
berlisensi [GPL-3.0](LICENSE). Data tiket dan lama kunjungan berasal dari 2020, jadi bisa sudah berubah. Foto
mengikuti lisensi atau hak cipta pemiliknya masing-masing (tertera di `photo.credit` dan `photo.page`).

Qomariyah, N. N., & Kazakov, D. (2021). A genetic-based pairwise trip planner recommender system.
*Journal of Big Data, 8*, 77. https://doi.org/10.1186/s40537-021-00470-6

## Tim

- Azhar Maulana (24/533487/PA/22582)
- Kukuh Agus Hermawan (24/533395/PA/22573)
