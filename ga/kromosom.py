"""
LANGKAH 6a - REPRESENTASI KROMOSOM (matriks hari x slot)
Satu baris per hari; baris hari d punya M_d slot. Tiap slot berisi (indeks kandidat lokal + 1) atau 0
(kosong). Urutan slot dalam satu hari = urutan kunjungan. Panjang kromosom = jumlah M_d.

  contoh 2 hari, M_d = 3:   hari 1 = [M, B, K]   hari 2 = [N, A, 0]

Aturan yang selalu dijaga (juga sesudah crossover dan mutasi):
  1. satu kandidat tidak muncul dua kali
  2. slot hari d hanya berisi kandidat dari C_d
  3. semua destinasi wajib ada (jika ada slot yang boleh dipakai)
Destinasi terkunci (simpan sebagian) menempati slot terdepan hari kuncinya dan tidak pernah diubah.
"""


def gene(i):
    return i + 1


def node(g):
    return g - 1


def clone(chrom):
    return [row[:] for row in chrom]


def used(chrom):
    return {g for row in chrom for g in row if g}


def locked_slots(problem, d):
    return len(problem.locked.get(d, ()))


def empty_chromosome(problem):
    chrom = [[0] * problem.M[d] for d in range(problem.D)]
    for d, daftar in problem.locked.items():
        for s, i in enumerate(daftar):
            chrom[d][s] = gene(i)
    return chrom


def place_mandatory(problem, chrom, i, rng, allow_replace=False):
    """Tempatkan destinasi wajib i di slot kosong acak pada hari yang C_d-nya memuat i.
    Jika allow_replace dan tidak ada slot kosong, ganti satu slot bukan wajib/terkunci. True jika berhasil."""
    days = [d for d in range(problem.D) if i in problem.C[d]]
    kosong = [(d, s) for d in days for s in range(locked_slots(problem, d), problem.M[d]) if chrom[d][s] == 0]
    if kosong:
        d, s = kosong[rng.randrange(len(kosong))]
        chrom[d][s] = gene(i)
        return True
    if allow_replace:
        ganti = [(d, s) for d in days for s in range(locked_slots(problem, d), problem.M[d])
                 if chrom[d][s] and node(chrom[d][s]) not in problem.mandatory]
        if ganti:
            d, s = ganti[rng.randrange(len(ganti))]
            chrom[d][s] = gene(i)
            return True
    return False


def random_chromosome(problem, rng):
    """Populasi awal: wajib ditempatkan dulu, lalu tiap hari diisi acak sampai min_d..M_d slot terisi."""
    chrom = empty_chromosome(problem)
    terkunci = {i for daftar in problem.locked.values() for i in daftar}
    for i in sorted(problem.mandatory - terkunci):
        place_mandatory(problem, chrom, i, rng)
    for d in range(problem.D):
        if problem.M[d] == 0:
            continue
        target = rng.randint(problem.min_d[d], problem.M[d])
        terisi = sum(1 for g in chrom[d] if g)
        pakai = used(chrom)
        pilihan = sorted(i for i in problem.C[d] if gene(i) not in pakai)
        rng.shuffle(pilihan)
        kosong = [s for s in range(problem.M[d]) if chrom[d][s] == 0]
        rng.shuffle(kosong)
        for s in kosong[: max(0, target - terisi)]:
            if not pilihan:
                break
            chrom[d][s] = gene(pilihan.pop())
    return chrom


def is_valid(problem, chrom):
    """Aturan 1 dan 2 (dipakai uji); aturan 3 dicek terpisah karena boleh gagal jika tak ada slot."""
    seen = set()
    for d, row in enumerate(chrom):
        if len(row) != problem.M[d]:
            return False
        for g in row:
            if not g:
                continue
            if g in seen or node(g) not in problem.C[d]:
                return False
            seen.add(g)
    return True
