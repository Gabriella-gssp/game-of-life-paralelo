# Game of Life Paralelo

Trabalho final da disciplina de Computação Paralela e Sistemas Distribuídos — implementação do Jogo da Vida de Conway em três versões (sequencial, com `threading` e com `multiprocessing`), com particionamento espacial do grid, sincronização de bordas via ghost rows e análise empírica de speedup.

**Aluna:** Gabriella Stefany Silva Pereira · **RA:** 2211288 · **Curso:** Ciência da Computação — 2026.1

## Estrutura

```
.
├── grid.py                  # Primitivas de grade: criação, evolução, particionamento
├── sequential.py             # Versão sequencial (baseline)
├── parallel_threads.py       # Versão paralela com threads
├── parallel_processes.py     # Versão paralela com processos
├── benchmark.py               # Execução dos benchmarks e geração do gráfico de speedup
├── visualizer.py               # Visualização interativa da simulação com pygame
├── main.py                    # CLI de entrada (benchmark / visualize)
├── relatorio/                  # Relatório técnico completo (md e pdf)
├── slides/                     # Slides da apresentação (reveal.js)
└── speedup.png                 # Gráfico de speedup gerado pelo benchmark
```

## Requisitos

- Python 3.10+
- Dependências em `requirements.txt`: `numpy`, `matplotlib`, `pygame`

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Uso

Rodar o benchmark e gerar o gráfico de speedup:

```bash
python main.py benchmark --sizes 500 1000 2000 --workers 2 4 8 --generations 100
```

Visualizar a simulação interativamente:

```bash
python main.py visualize --rows 150 --cols 200
```

## Abordagem

O grid é dividido horizontalmente em faixas entre os workers (threads ou processos). A única dependência entre faixas adjacentes ocorre nas bordas, resolvida com **ghost rows** (linhas fantasma) trocadas antes de cada geração. Um *double-buffering* evita leitura/escrita simultâneas no mesmo grid. Os resultados de speedup obtidos são analisados à luz da Lei de Amdahl no relatório técnico.

Veja o relatório completo em [`relatorio/relatorio.md`](relatorio/relatorio.md) (ou [`relatorio/relatorio.pdf`](relatorio/relatorio.pdf)) e os slides da apresentação em [`slides/`](slides/).
