import numpy as np
from grid import evolve_full_grid


def run_sequential(grid: np.ndarray, n_generations: int) -> np.ndarray:
    current = grid.copy()
    for _ in range(n_generations):
        current = evolve_full_grid(current)
    return current
