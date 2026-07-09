"""
Benchmark comparativo entre as três versões do Game of Life.

Executa cada versão com diferentes tamanhos de grid e números de workers,
mede o tempo de execução e gera um gráfico de speedup salvo em speedup.png.
"""

import time
import numpy as np
import matplotlib.pyplot as plt

from grid import create_random_grid
from sequential import run_sequential
from parallel_threads import run_parallel_threads
from parallel_processes import run_parallel_processes


def _time(fn, *args) -> float:
    t0 = time.perf_counter()
    fn(*args)
    return time.perf_counter() - t0


def run_benchmark(
    grid_sizes: tuple = (500, 1000, 2000),
    worker_counts: tuple = (2, 4, 8),
    n_generations: int = 100,
    seed: int = 42,
) -> dict:
    all_results = {}

    for size in grid_sizes:
        print(f"\n{'='*50}")
        print(f"  Grid {size}×{size} | {n_generations} gerações")
        print(f"{'='*50}")

        grid = create_random_grid(size, size, seed=seed)
        r: dict = {"threads": {}, "processes": {}}

        seq = _time(run_sequential, grid, n_generations)
        print(f"  {'Sequencial':<18} {seq:7.3f}s  speedup: 1.00x")
        r["sequential"] = seq

        for n in worker_counts:
            t = _time(run_parallel_threads, grid, n, n_generations)
            print(f"  {f'{n} threads':<18} {t:7.3f}s  speedup: {seq/t:.2f}x")
            r["threads"][n] = t

            t = _time(run_parallel_processes, grid, n, n_generations)
            print(f"  {f'{n} processos':<18} {t:7.3f}s  speedup: {seq/t:.2f}x")
            r["processes"][n] = t

        all_results[size] = r

    return all_results


def plot_speedup(all_results: dict, worker_counts: tuple = (2, 4, 8)) -> None:
    sizes = list(all_results.keys())
    fig, axes = plt.subplots(1, len(sizes), figsize=(6 * len(sizes), 5), squeeze=False)

    for ax, size in zip(axes[0], sizes):
        data = all_results[size]
        seq = data["sequential"]

        th_sp = [seq / data["threads"][n] for n in worker_counts]
        pr_sp = [seq / data["processes"][n] for n in worker_counts]

        ax.plot(worker_counts, list(worker_counts), "k--", alpha=0.4, label="Ideal (linear)")
        ax.plot(worker_counts, th_sp, "b-o", label="Threads")
        ax.plot(worker_counts, pr_sp, "r-o", label="Processos")
        ax.set_title(f"Grid {size}×{size}")
        ax.set_xlabel("Número de Workers")
        ax.set_ylabel("Speedup")
        ax.legend()
        ax.grid(True, alpha=0.3)
        ax.set_xticks(list(worker_counts))

    plt.suptitle("Speedup — Game of Life Paralelo", fontsize=13, fontweight="bold")
    plt.tight_layout()
    plt.savefig("speedup.png", dpi=150, bbox_inches="tight")
    print("\nGráfico salvo em speedup.png")
    plt.show()


if __name__ == "__main__":
    wc = (2, 4, 8)
    results = run_benchmark(worker_counts=wc)
    plot_speedup(results, wc)
