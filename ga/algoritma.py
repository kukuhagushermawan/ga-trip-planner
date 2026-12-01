"""
LANGKAH 6 - SATU RUN GA 

  populasi = 100 kromosom acak (destinasi wajib ditempatkan lebih dulu)
  ulang sampai 200 generasi atau 100 generasi tanpa perbaikan:
      dekode + fitness tiap kromosom, urutkan leksikografis (W, -U, V, -J, -B)
      2 terbaik disalin (elitisme)
      sisanya: turnamen 3 -> crossover per hari (0,8) -> mutasi 0,05 per slot -> perbaikan
  kromosom terbaik -> normalisasi -> pencarian lokal -> dekoder -> rencana akhir
"""
import random
import time
from dataclasses import dataclass, field, replace

from .fitness import decode
from .kromosom import clone, random_chromosome
from .operators import day_crossover, local_search, mutate, normalize, repair, tournament_select


@dataclass
class GAConfig:
    pop_size: int = 100
    generations: int = 200
    crossover_rate: float = 0.8
    mutation_rate: float = 0.05  # per slot
    elite: int = 2
    tournament_k: int = 3
    stagnation_limit: int = 100
    seed: int = 42
    local_search: bool = True
    faktor_variasi: float = None  # None = memakai faktor bawaan Problem (0,7); diisi saat tuning


def validate_config(c):
    errors = []
    if c.pop_size < 4:
        errors.append("populasi minimal 4")
    if c.generations < 1:
        errors.append("generasi minimal 1")
    if not 0 <= c.crossover_rate <= 1:
        errors.append("peluang crossover 0 sampai 1")
    if not 0 <= c.mutation_rate <= 1:
        errors.append("peluang mutasi 0 sampai 1")
    if not 0 <= c.elite < c.pop_size:
        errors.append("jumlah elit 0 sampai populasi - 1")
    if c.tournament_k < 2:
        errors.append("ukuran turnamen minimal 2")
    if c.faktor_variasi is not None and not 0 < c.faktor_variasi <= 1:
        errors.append("faktor variasi harus di antara 0 dan 1")
    if c.stagnation_limit < 1:
        errors.append("batas stagnasi minimal 1")
    if errors:
        raise ValueError("Konfigurasi GA tidak valid: " + ", ".join(errors))


@dataclass
class GAResult:
    chromosome: list
    plan: object
    plan_before_ls: object
    history: list = field(default_factory=list)  # fitness terbaik per generasi
    generations_run: int = 0
    best_generation: int = 0  # generasi saat fitness terbaik (sebelum pencarian lokal) tercapai
    stopped_by: str = "generasi"  # "generasi" | "stagnasi"
    evaluations: int = 0
    seconds: float = 0.0


class Evaluator:
    """Dekoder dengan cache; menghitung jumlah dekode yang benar-benar dijalankan."""

    def __init__(self, problem):
        self.problem = problem
        self.cache = {}
        self.calls = 0

    def plan(self, chrom):
        key = tuple(tuple(r) for r in chrom)
        hit = self.cache.get(key)
        if hit is None:
            self.calls += 1
            hit = decode(self.problem, chrom)
            if len(self.cache) > 200_000:
                self.cache.clear()
            self.cache[key] = hit
        return hit

    def fitness(self, chrom):
        return self.plan(chrom).fitness


def run_ga(problem, config=None, on_generation=None):
    """Satu run GA. on_generation(generasi, fitness_terbaik) dipanggil tiap generasi (opsional)."""
    cfg = config or GAConfig()
    validate_config(cfg)
    if cfg.faktor_variasi is not None:
        problem = replace(problem, faktor_variasi=cfg.faktor_variasi)
    rng = random.Random(cfg.seed)
    ev = Evaluator(problem)
    t0 = time.perf_counter()

    population = [random_chromosome(problem, rng) for _ in range(cfg.pop_size)]
    best_chrom, best_fit = None, None
    history, no_improve, gen_run, best_gen, stopped = [], 0, 0, 0, "generasi"

    for gen in range(1, cfg.generations + 1):
        gen_run = gen
        keys = [ev.fitness(c) for c in population]
        order = sorted(range(len(population)), key=lambda i: keys[i], reverse=True)
        top = order[0]
        if best_fit is None or keys[top] > best_fit:
            best_fit, best_chrom, best_gen, no_improve = keys[top], clone(population[top]), gen, 0
        else:
            no_improve += 1
        history.append(best_fit)
        if on_generation:
            on_generation(gen, best_fit)
        if no_improve >= cfg.stagnation_limit:
            stopped = "stagnasi"
            break

        new = [clone(population[i]) for i in order[: cfg.elite]]
        while len(new) < cfg.pop_size:
            father = population[tournament_select(keys, cfg.tournament_k, rng)]
            mother = population[tournament_select(keys, cfg.tournament_k, rng)]
            if rng.random() < cfg.crossover_rate:
                child = day_crossover(problem, father, mother, rng)
            else:
                child = clone(father)
            mutate(problem, child, cfg.mutation_rate, rng)
            new.append(repair(problem, child, rng))
        population = new

    plan_before = ev.plan(best_chrom)
    if cfg.local_search:
        final = local_search(problem, best_chrom, rng)
    else:
        final = normalize(problem, best_chrom)
    plan = decode(problem, final)
    return GAResult(
        chromosome=final, plan=plan, plan_before_ls=plan_before, history=history, generations_run=gen_run,
        best_generation=best_gen, stopped_by=stopped, evaluations=ev.calls, seconds=time.perf_counter() - t0,
    )
