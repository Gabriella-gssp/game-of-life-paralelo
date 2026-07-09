"""
Versão paralela com processos.

Cada processo tem memória isolada (sem GIL), o que permite paralelismo real em
operações CPU-bound. O custo é a comunicação inter-processo (IPC): o grid é
serializado (tobytes) e enviado a cada worker via Pool.map a cada geração.

O Pool é criado uma única vez e reutilizado em todas as gerações para evitar
o overhead de spawn/join de processos repetidamente.
"""

import numpy as np
import multiprocessing as mp
from grid import evolve_strip_with_ghosts, partition_rows


def _worker(args: tuple) -> tuple:
    """Função de topo de módulo exigida pelo multiprocessing para ser picklável."""
    strip_bytes, swg_shape, start, end = args
    # Reconstrução local — zero cópia via frombuffer (read-only), cópia só na vstack do caller.
    strip_with_ghosts = np.frombuffer(strip_bytes, dtype=np.uint8).reshape(swg_shape)
    return start, end, evolve_strip_with_ghosts(strip_with_ghosts)


def _build_strip_with_ghosts(grid: np.ndarray, start: int, end: int) -> np.ndarray:
    rows = grid.shape[0]
    ghost_top_idx = (start - 1) % rows
    ghost_bot_idx = end % rows
    return np.vstack([
        grid[ghost_top_idx : ghost_top_idx + 1],
        grid[start:end],
        grid[ghost_bot_idx : ghost_bot_idx + 1],
    ])


def run_parallel_processes(grid: np.ndarray, n_workers: int, n_generations: int) -> np.ndarray:
    strips = partition_rows(grid.shape[0], n_workers)
    current = grid.copy()

    with mp.Pool(n_workers) as pool:
        for _ in range(n_generations):
            # Envia só a faixa + linhas fantasma de cada worker, não o grid inteiro.
            # Reduz o tráfego IPC de O(grid × workers) para O(grid + 2*rows*workers).
            swgs = [_build_strip_with_ghosts(current, s, e) for s, e in strips]
            args = [(swg.tobytes(), swg.shape, s, e) for swg, (s, e) in zip(swgs, strips)]
            results = pool.map(_worker, args)

            nxt = np.empty_like(current)
            for start, end, strip in results:
                nxt[start:end] = strip
            current = nxt

    return current
