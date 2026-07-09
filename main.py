"""
Game of Life Paralelo — Trabalho Final de Computação Paralela e Sistemas Distribuídos

Uso:
  python main.py benchmark [--sizes 500 1000 2000] [--workers 2 4 8] [--generations 100]
  python main.py visualize [--rows 150] [--cols 200]
"""

import argparse
import multiprocessing as mp
import sys


def _benchmark(args: argparse.Namespace) -> None:
    from benchmark import run_benchmark, plot_speedup
    wc = tuple(args.workers)
    results = run_benchmark(
        grid_sizes=tuple(args.sizes),
        worker_counts=wc,
        n_generations=args.generations,
    )
    plot_speedup(results, wc)


def _visualize(args: argparse.Namespace) -> None:
    from visualizer import run_visualizer
    run_visualizer(rows=args.rows, cols=args.cols)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Game of Life Paralelo",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    bench = sub.add_parser("benchmark", help="Rodar benchmark e gerar gráfico de speedup")
    bench.add_argument("--sizes", nargs="+", type=int, default=[500, 1000, 2000],
                       metavar="N", help="Tamanhos de grid (default: 500 1000 2000)")
    bench.add_argument("--workers", nargs="+", type=int, default=[2, 4, 8],
                       metavar="N", help="Números de workers (default: 2 4 8)")
    bench.add_argument("--generations", type=int, default=100,
                       help="Gerações por execução (default: 100)")

    viz = sub.add_parser("visualize", help="Visualizar simulação com pygame")
    viz.add_argument("--rows", type=int, default=150, help="Linhas do grid (default: 150)")
    viz.add_argument("--cols", type=int, default=200, help="Colunas do grid (default: 200)")

    return parser


if __name__ == "__main__":
    # Obrigatório para multiprocessing funcionar corretamente no Windows/macOS.
    mp.set_start_method("spawn", force=True) if sys.platform != "linux" else None

    args = build_parser().parse_args()

    if args.command == "benchmark":
        _benchmark(args)
    elif args.command == "visualize":
        _visualize(args)
