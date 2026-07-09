import numpy as np


def create_random_grid(rows: int, cols: int, density: float = 0.3, seed: int = 42) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return rng.choice([0, 1], size=(rows, cols), p=[1 - density, density]).astype(np.uint8)


def _count_neighbors(padded: np.ndarray, H: int, W: int) -> np.ndarray:
    neighbors = np.zeros((H, W), dtype=np.uint8)
    for dr in (-1, 0, 1):
        for dc in (-1, 0, 1):
            if dr == 0 and dc == 0:
                continue
            neighbors += padded[1 + dr : 1 + dr + H, 1 + dc : 1 + dc + W]
    return neighbors


def evolve_full_grid(grid: np.ndarray) -> np.ndarray:
    """Evolui o grid completo com condições de contorno toroidais."""
    padded = np.pad(grid, 1, mode="wrap")
    H, W = grid.shape
    n = _count_neighbors(padded, H, W)
    alive = grid == 1
    return ((n == 3) | (alive & (n == 2))).astype(np.uint8)


def evolve_strip_with_ghosts(strip_with_ghosts: np.ndarray) -> np.ndarray:
    """Evolui as linhas internas de uma faixa que já inclui linhas fantasma no topo e na base."""
    H = strip_with_ghosts.shape[0] - 2
    W = strip_with_ghosts.shape[1]
    # Padeia só horizontalmente; as linhas fantasma cobrem as bordas verticais.
    padded = np.pad(strip_with_ghosts, ((0, 0), (1, 1)), mode="wrap")
    n = _count_neighbors(padded, H, W)
    inner = strip_with_ghosts[1:-1]
    alive = inner == 1
    return ((n == 3) | (alive & (n == 2))).astype(np.uint8)


def partition_rows(total_rows: int, n_workers: int) -> list[tuple[int, int]]:
    """Divide as linhas do grid em n_workers faixas o mais uniformes possível."""
    base = total_rows // n_workers
    remainder = total_rows % n_workers
    strips, start = [], 0
    for i in range(n_workers):
        end = start + base + (1 if i < remainder else 0)
        strips.append((start, end))
        start = end
    return strips
