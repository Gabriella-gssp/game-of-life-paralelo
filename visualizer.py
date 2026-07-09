"""
Visualizador do Game of Life usando pygame.

Teclas:
  ESC / Q  → sair
  SPACE    → pausar/retomar
  R        → reiniciar com novo grid aleatório
"""

import sys
import numpy as np

try:
    import pygame
    import pygame.surfarray as surfarray
except ImportError:
    print("pygame não encontrado. Instale com: pip install pygame")
    sys.exit(1)

from grid import create_random_grid, evolve_full_grid

CELL = 4
COLOR_ALIVE = np.array([0, 220, 80], dtype=np.uint8)
COLOR_DEAD = np.array([15, 15, 15], dtype=np.uint8)
FPS = 20


def _render(screen: "pygame.Surface", grid: np.ndarray, cell: int) -> None:
    rows, cols = grid.shape
    # Constrói imagem RGB: grid.T porque surfarray usa (width, height)
    mask = grid.T[:, :, np.newaxis]  # (cols, rows, 1)
    rgb = np.where(mask == 1, COLOR_ALIVE, COLOR_DEAD)  # (cols, rows, 3)
    small = pygame.surfarray.make_surface(rgb)
    scaled = pygame.transform.scale(small, (cols * cell, rows * cell))
    screen.blit(scaled, (0, 0))


def run_visualizer(rows: int = 150, cols: int = 200, cell: int = CELL) -> None:
    grid = create_random_grid(rows, cols)

    pygame.init()
    screen = pygame.display.set_mode((cols * cell, rows * cell))
    clock = pygame.time.Clock()

    gen = 0
    paused = False

    while True:
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                return
            if event.type == pygame.KEYDOWN:
                if event.key in (pygame.K_ESCAPE, pygame.K_q):
                    pygame.quit()
                    return
                if event.key == pygame.K_SPACE:
                    paused = not paused
                if event.key == pygame.K_r:
                    grid = create_random_grid(rows, cols)
                    gen = 0

        _render(screen, grid, cell)
        status = "PAUSADO" if paused else f"Geração {gen}"
        pygame.display.set_caption(f"Game of Life | {status} | [SPACE] pausar  [R] reiniciar")
        pygame.display.flip()

        if not paused:
            grid = evolve_full_grid(grid)
            gen += 1

        clock.tick(FPS)
