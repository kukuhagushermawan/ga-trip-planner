"""
LANGKAH 6c - OPERATOR GENETIKA DAN PENCARIAN LOKAL
  seleksi      turnamen ukuran k (pembandingan fitness leksikografis; seri -> yang terambil lebih dulu)
  crossover    per hari: anak mengambil baris hari d utuh dari ayah ATAU ibu (peluang sama), lalu perbaikan
  mutasi       peluang per slot; satu dari empat jenis: ganti, tukar dalam hari, pindah hari, kosongkan/isi
  perbaikan    duplikat kedua dikosongkan; wajib yang hilang dimasukkan kembali
  pencarian    lokal (memetik) pada kromosom terbaik sesudah GA: first improvement
"""
from .fitness import decode
from .kromosom import gene, locked_slots, node, place_mandatory, used

# ---- Seleksi ----------------------------------------------------------------------------------------


def tournament_select(keys, k, rng):
    best = rng.randrange(len(keys))
    for _ in range(k - 1):
        challenger = rng.randrange(len(keys))
        if keys[challenger] > keys[best]:
            best = challenger
    return best


# ---- Perbaikan --------------------------------------------------------------------------------------


def repair(problem, chrom, rng):
    """Kosongkan kemunculan kedua kandidat duplikat, lalu masukkan kembali destinasi wajib yang hilang."""
    seen = set()
    for d in range(problem.D):
        for s, g in enumerate(chrom[d]):
            if not g:
                continue
            if g in seen or node(g) not in problem.C[d]:
                chrom[d][s] = 0
            else:
                seen.add(g)
    hilang = sorted(i for i in problem.mandatory if gene(i) not in seen)
    for i in hilang:
        place_mandatory(problem, chrom, i, rng, allow_replace=True)
    return chrom


# ---- Crossover --------------------------------------------------------------------------------------


def day_crossover(problem, father, mother, rng):
    """Satu hari = kumpulan tempat yang sudah muat dan berdekatan, jadi diwariskan utuh."""
    child = [(father[d] if rng.random() < 0.5 else mother[d])[:] for d in range(problem.D)]
    return repair(problem, child, rng)


# ---- Mutasi -----------------------------------------------------------------------------------------


def _unused(problem, chrom, d):
    pakai = used(chrom)
    return sorted(i for i in problem.C[d] if gene(i) not in pakai)


def mutate(problem, chrom, rate, rng):
    """Untuk setiap slot (kecuali slot terkunci), dengan peluang `rate` jalankan satu dari empat mutasi."""
    applied = []
    for d in range(problem.D):
        for s in range(locked_slots(problem, d), problem.M[d]):
            if rng.random() >= rate:
                continue
            kind = rng.choice(("ganti", "tukar", "pindah", "kosong_isi"))
            if _mutate_slot(problem, chrom, d, s, kind, rng):
                applied.append(kind)
    return applied


def _mutate_slot(problem, chrom, d, s, kind, rng):
    g = chrom[d][s]
    wajib = bool(g) and node(g) in problem.mandatory
    if kind == "ganti":
        if not g or wajib:
            return False
        pilihan = _unused(problem, chrom, d)
        if not pilihan:
            return False
        chrom[d][s] = gene(rng.choice(pilihan))
        return True
    if kind == "tukar":
        lain = [t for t in range(locked_slots(problem, d), problem.M[d]) if t != s]
        if not lain:
            return False
        t = rng.choice(lain)
        chrom[d][s], chrom[d][t] = chrom[d][t], chrom[d][s]
        return True
    if kind == "pindah":
        if not g:
            return False
        tujuan = [(e, t) for e in range(problem.D) if e != d and node(g) in problem.C[e]
                  for t in range(locked_slots(problem, e), problem.M[e]) if chrom[e][t] == 0]
        if not tujuan:
            return False
        e, t = rng.choice(tujuan)
        chrom[e][t], chrom[d][s] = g, 0
        return True
    # kosong_isi
    if g:
        if wajib:
            return False
        chrom[d][s] = 0
        return True
    pilihan = _unused(problem, chrom, d)
    if not pilihan:
        return False
    chrom[d][s] = gene(rng.choice(pilihan))
    return True


# ---- Pencarian lokal --------------------------------------------------------------------------------


def normalize(problem, chrom):
    """Kosongkan tempat yang dilewati dekoder dan rapatkan slot, sehingga kromosom = rencana yang tampil."""
    plan = decode(problem, chrom)
    out = []
    for d in range(problem.D):
        kunci = [gene(i) for i in problem.locked.get(d, ())]  # slot terkunci tidak pernah diubah
        row = kunci + [gene(v.node) for v in plan.days[d].visits if gene(v.node) not in kunci]
        out.append(row + [0] * (problem.M[d] - len(row)))
    return out


def _rows(problem, chrom):
    return [[g for g in row if g] for row in chrom]


def _build(problem, rows):
    return [rows[d] + [0] * (problem.M[d] - len(rows[d])) for d in range(problem.D)]


def neighbours(problem, chrom):
    """Semua perubahan kecil (sebagai fungsi pembuat kromosom baru) dari kromosom ternormalisasi."""
    rows = _rows(problem, chrom)
    lock = [locked_slots(problem, d) for d in range(problem.D)]
    pakai = {g for r in rows for g in r}
    moves = []
    filled = [(d, p) for d in range(problem.D) for p in range(lock[d], len(rows[d]))]
    for d, p in filled:  # pindahkan satu destinasi ke hari lain (semua posisi sisip)
        g = rows[d][p]
        for e in range(problem.D):
            if e == d or node(g) not in problem.C[e] or len(rows[e]) >= problem.M[e]:
                continue
            for q in range(lock[e], len(rows[e]) + 1):
                moves.append(("pindah", d, p, e, q))
    for a in range(len(filled)):  # tukar dua destinasi
        for b in range(a + 1, len(filled)):
            (d, p), (e, q) = filled[a], filled[b]
            if node(rows[d][p]) in problem.C[e] and node(rows[e][q]) in problem.C[d]:
                moves.append(("tukar", d, p, e, q))
    for d, p in filled:  # ganti di posisi yang sama, atau buang lalu tambah kandidat lain di posisi lain hari itu
        if node(rows[d][p]) in problem.mandatory:
            continue
        for i in sorted(problem.C[d]):
            if gene(i) in pakai:
                continue
            moves.append(("ganti", d, p, i))
            for q in range(lock[d], len(rows[d])):
                if q != p:
                    moves.append(("buang_tambah", d, p, q, i))
    for e in range(problem.D):  # tambah kandidat belum dipakai di slot kosong (semua posisi sisip)
        if len(rows[e]) >= problem.M[e]:
            continue
        for i in sorted(problem.C[e]):
            if gene(i) not in pakai:
                for q in range(lock[e], len(rows[e]) + 1):
                    moves.append(("tambah", e, q, i))
    return rows, moves


def apply_move(problem, rows, mv):
    r = [row[:] for row in rows]
    if mv[0] == "pindah":
        _, d, p, e, q = mv
        g = r[d].pop(p)
        r[e].insert(q, g)
    elif mv[0] == "tukar":
        _, d, p, e, q = mv
        r[d][p], r[e][q] = r[e][q], r[d][p]
    elif mv[0] == "ganti":
        _, d, p, i = mv
        r[d][p] = gene(i)
    elif mv[0] == "buang_tambah":
        _, d, p, q, i = mv
        r[d].pop(p)
        r[d].insert(q, gene(i))
    else:
        _, e, q, i = mv
        r[e].insert(q, gene(i))
    return _build(problem, r)


def local_search(problem, chrom, rng, max_passes=50):
    """First improvement: terima perubahan pertama yang memperbaiki fitness, lalu ulang dari awal.
    Berhenti setelah satu putaran penuh tanpa perbaikan. Urutan percobaan diacak dengan rng GA."""
    current = normalize(problem, chrom)
    best = decode(problem, current).fitness
    for _ in range(max_passes):
        rows, moves = neighbours(problem, current)
        rng.shuffle(moves)
        improved = False
        for mv in moves:
            cand = apply_move(problem, rows, mv)
            f = decode(problem, cand).fitness
            if f > best:
                current, best, improved = normalize(problem, cand), f, True
                break
        if not improved:
            break
    return current
