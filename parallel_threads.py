"""
Versão paralela com threads.

Cada thread processa sua faixa do grid. O double-buffer (buffers[0]/buffers[1])
garante que nenhuma thread leia dados que outra ainda está escrevendo.
A ação do Barrier faz o swap atômico entre as duas versões do grid antes de
liberar as threads para a próxima geração.

Nota: em Python, o GIL (Global Interpreter Lock) impede execução paralela real
de código Python puro. Contudo, operações NumPy liberam o GIL internamente,
então threads com NumPy podem oferecer algum ganho em grids grandes — mas
inferior ao de processos separados.
"""

import threading
import numpy as np
from grid import evolve_strip_with_ghosts, partition_rows


def _worker(buffers: list, start: int, end: int, barrier: threading.Barrier, n_gen: int) -> None:
    rows = buffers[0].shape[0]
    for _ in range(n_gen):
        current = buffers[0]
        nxt = buffers[1]

        ghost_top_idx = (start - 1) % rows
        ghost_bot_idx = end % rows
        strip_with_ghosts = np.vstack([
            current[ghost_top_idx : ghost_top_idx + 1],
            current[start:end],
            current[ghost_bot_idx : ghost_bot_idx + 1],
        ])

        nxt[start:end] = evolve_strip_with_ghosts(strip_with_ghosts)
        barrier.wait()  # swap acontece aqui via action; próxima iteração lê buffers[0] correto


def run_parallel_threads(grid: np.ndarray, n_workers: int, n_generations: int) -> np.ndarray:
    buffers = [grid.copy(), np.zeros_like(grid)]

    def _swap() -> None:
        buffers[0], buffers[1] = buffers[1], buffers[0]

    barrier = threading.Barrier(n_workers, action=_swap)
    strips = partition_rows(grid.shape[0], n_workers)

    threads = [
        threading.Thread(target=_worker, args=(buffers, s, e, barrier, n_generations))
        for s, e in strips
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    return buffers[0]
