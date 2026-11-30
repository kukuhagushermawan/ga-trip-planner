"""
PARAMETER PENGEMBANG
Semua angka yang diatur tim (bukan diisi pengguna) dikumpulkan di sini supaya mudah diubah dan diuji.
Sumber tiap nilai: dokumen "Rancangan Sistem Perencana Wisata Jakarta (GA, Team OP)", tabel Parameter pengembang.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Moda:
    nama: str
    bensin_rp_per_liter: int  # untuk taksi: tarif per km (Rp), dengan km_per_liter = 1
    km_per_liter: int
    kapasitas: int  # orang per kendaraan
    parkir: int  # Rp per kunjungan per kendaraan
    faktor_waktu: float = 1.0

    def biaya_ruas(self, jarak_meter, jumlah_kendaraan):
        """ceil(km x biaya per km x kendaraan), dihitung dengan bilangan bulat supaya pembulatan eksak."""
        pembilang = jarak_meter * self.bensin_rp_per_liter * jumlah_kendaraan
        penyebut = self.km_per_liter * 1000
        return -(-pembilang // penyebut)


MODA = {
    # Tarif taksi online Rp5.000/km tanpa tarif dasar (kode lama dan Paper 2; dalam batas Permenhub 118/2018 Zona I)
    "taksi": Moda("Taksi online", bensin_rp_per_liter=5000, km_per_liter=1, kapasitas=4, parkir=0),
    # Pertalite Rp10.000/liter; mobil 12 km/liter (Rp833,33/km); parkir Rp5.000 per kunjungan (Pergub DKI 31/2017)
    "mobil": Moda("Mobil pribadi", bensin_rp_per_liter=10000, km_per_liter=12, kapasitas=4, parkir=5000),
    # Motor 40 km/liter (Rp250/km); kapasitas 2 orang; parkir Rp2.000 per kunjungan
    "motor": Moda("Motor pribadi", bensin_rp_per_liter=10000, km_per_liter=40, kapasitas=2, parkir=2000),
}

FAKTOR_VARIASI = 0.7  # f_i = 0,7^(peringkat - 1) dalam kelompok tag utama
BATAS_TEKNIS_SLOT = 8  # slot maksimum per hari, mencegah kromosom terlalu panjang

HARI = ["minggu", "senin", "selasa", "rabu", "kamis", "jumat", "sabtu"]  # 0 = Minggu, sama dengan Google Places

# Nama jenis tempat (tag dataset) dalam bahasa Indonesia, dipakai di alasan, peringatan, dan UI.
LABEL_TAG = {
    "museum": "museum",
    "history": "sejarah",
    "art-and-culture": "seni dan budaya",
    "outdoors": "alam terbuka",
    "kids-friendly": "ramah anak",
    "amusement-park": "taman hiburan",
    "beach": "pantai",
    "local-favorite": "favorit warga",
}
