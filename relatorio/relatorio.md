# Relatório Técnico
## Game of Life Paralelo: Particionamento Espacial, Sincronização de Bordas e Análise de Speedup em Python

**Disciplina:** Computação Paralela e Sistemas Distribuídos  
**Curso:** Ciência da Computação — 2026.1  
**Aluna:** Gabriella Stefany Silva Pereira  
**RA:** 2211288

---

## 1. Introdução

O Jogo da Vida de Conway (*Game of Life*) é um autômato celular bidimensional proposto pelo matemático John Conway em 1970. Ele consiste em um grid de células, cada uma podendo estar viva (1) ou morta (0). A cada geração, o estado de cada célula é determinado exclusivamente pelo número de vizinhos vivos nos oito vizinhos imediatos, seguindo quatro regras simples:

1. Uma célula viva com menos de 2 vizinhos vivos morre por solidão.
2. Uma célula viva com 2 ou 3 vizinhos vivos sobrevive.
3. Uma célula viva com mais de 3 vizinhos vivos morre por superpopulação.
4. Uma célula morta com exatamente 3 vizinhos vivos torna-se viva por reprodução.

Apesar da simplicidade das regras, o sistema exibe comportamentos emergentes complexos e é computacionalmente custoso em grids grandes. Para um grid de tamanho N×N, cada geração exige O(N²) operações de leitura de vizinhos, contagem e aplicação de regras. Para grids de 2000×2000 células evoluindo ao longo de centenas de gerações, o custo acumulado é significativo.

Este trabalho propõe, implementa e analisa uma solução paralela para o Game of Life em Python, comparando três abordagens: execução sequencial como linha de base, paralelismo com threads (`threading`) e paralelismo com processos (`multiprocessing`). O objetivo central é medir os ganhos de desempenho, compreender as limitações de cada modelo e relacionar os resultados empíricos aos conceitos teóricos da disciplina, em particular à Lei de Amdahl.

---

## 2. Justificativa Técnica

### 2.1 Por que o problema se beneficia de paralelismo

A propriedade fundamental que torna o Game of Life paralelizável é a **independência de dados por geração**: o estado de cada célula na geração *t+1* depende apenas do estado de seus vizinhos na geração *t*, e não do estado de nenhuma outra célula que também está sendo calculada naquela mesma geração. Isso significa que, dado o grid completo da geração atual, todas as células podem ser calculadas simultaneamente, sem nenhuma dependência entre elas durante o cálculo.

Essa característica classifica o problema como **embarrassingly parallel** (ou seja, trivialmente paralelizável) dentro de cada geração — exceto pelo tratamento das bordas entre faixas, como discutido adiante.

### 2.2 Decomposição natural do domínio

A estratégia de paralelização mais intuitiva é a **decomposição por domínio**: o grid é dividido horizontalmente em faixas, e cada worker (thread ou processo) é responsável por calcular a próxima geração das células dentro de sua faixa. Para um grid de 2000×2000 dividido entre 4 workers, cada um processa uma faixa de 500×2000 células independentemente.

A única dependência entre faixas adjacentes ocorre nas bordas: as células da última linha de uma faixa dependem da primeira linha da faixa seguinte, e vice-versa. Essa dependência é resolvida com **linhas fantasma** (*ghost rows*), cópias temporárias das linhas de fronteira trocadas entre faixas adjacentes antes de cada geração.

### 2.3 Requisitos técnicos relevantes

| Requisito | Como se manifesta no problema |
|---|---|
| Divisão de tarefas | Particionamento horizontal do grid entre workers |
| Sincronização | Barrier ao final de cada geração; troca de linhas fantasma |
| Consistência | Double-buffering para evitar leitura/escrita simultâneas no mesmo grid |
| Desempenho | Speedup mensurável em grids grandes (N ≥ 2000) |
| Escalabilidade | Análise de speedup em função do número de workers |

---

## 3. Descrição da Solução

A solução é composta por sete módulos Python com responsabilidades bem definidas:

```
game_of_life/
├── grid.py                # Primitivas de grade: criação, evolução, particionamento
├── sequential.py          # Versão sequencial (baseline)
├── parallel_threads.py    # Versão paralela com threads
├── parallel_processes.py  # Versão paralela com processos
├── benchmark.py           # Medição de tempo e geração do gráfico de speedup
├── visualizer.py          # Visualização em tempo real com pygame
└── main.py                # Interface de linha de comando (CLI)
```

### 3.1 Módulo `grid.py` — Primitivas compartilhadas

Este módulo centraliza a lógica de evolução de células para que todas as variantes (sequencial, threads, processos) usem exatamente o mesmo algoritmo, garantindo comparação justa e corretude verificável.

**Contagem de vizinhos por slicing com padding:**  
Em vez de iterar célula por célula com loops Python (O(N²) chamadas ao interpretador), a solução usa NumPy para vetorizar a contagem de vizinhos inteiramente em C. O grid é expandido com uma borda de uma célula usando condições de contorno toroidais (`np.pad(..., mode='wrap')`), e a soma dos 8 deslocamentos possíveis é calculada com operações de slice sobre arrays:

```python
padded = np.pad(grid, 1, mode='wrap')   # bordas toroidais
for dr in (-1, 0, 1):
    for dc in (-1, 0, 1):
        if dr == 0 and dc == 0:
            continue
        neighbors += padded[1+dr : 1+dr+H, 1+dc : 1+dc+W]
```

O resultado é um array `neighbors` onde cada posição contém o número de vizinhos vivos da célula correspondente. As regras do Game of Life são então aplicadas com operações booleanas vetorizadas:

```python
alive = grid == 1
nova_geracao = ((neighbors == 3) | (alive & (neighbors == 2))).astype(np.uint8)
```

**Função `partition_rows`:**  
Divide N linhas em `n_workers` faixas o mais uniformes possível. Quando N não é divisível por `n_workers`, as primeiras `N % n_workers` faixas recebem uma linha extra. Isso garante balanceamento de carga estático e elimina faixas vazias.

**Função `evolve_strip_with_ghosts`:**  
Versão da evolução que opera sobre uma faixa que já inclui uma linha fantasma no topo e outra na base. O padding horizontal é aplicado normalmente (`mode='wrap'`), mas o padding vertical não é necessário — as linhas fantasma já fornecem o contexto. Isso permite que cada worker evolua sua faixa de forma completamente independente, com a mesma lógica de contagem de vizinhos.

---

## 4. Modelo de Execução

### 4.1 Versão sequencial

A versão sequencial é um loop simples sobre `n_generations` chamadas à função `evolve_full_grid`. Ela serve como baseline e referência para o cálculo de speedup. Não há threads, processos, sincronização nem comunicação.

```
Geração G:
  1. Aplicar regras a todas as N×N células  →  novo grid
  2. Substituir grid atual pelo novo grid
  3. Repetir para geração G+1
```

### 4.2 Versão com threads — double-buffer e Barrier com ação atômica

Cada thread recebe uma faixa do grid e a processa repetidamente por `n_generations` gerações. O desafio central é garantir que nenhuma thread leia dados que outra ainda está escrevendo para a geração seguinte.

A solução adota **double-buffering**: dois arrays NumPy (`buffers[0]` e `buffers[1]`) são mantidos. Em cada geração, todas as threads leem de `buffers[0]` (grid atual) e escrevem em `buffers[1]` (próximo grid). Ao final de cada geração, os buffers são trocados atomicamente.

A sincronização é feita com `threading.Barrier`, que tem suporte nativo a uma **ação de barreira** — uma função executada exatamente uma vez, por um único thread escolhido internamente, antes de liberar todos os threads que estão esperando:

```python
def _swap():
    buffers[0], buffers[1] = buffers[1], buffers[0]

barrier = threading.Barrier(n_workers, action=_swap)
```

O fluxo de execução de cada thread é:

```
Para cada geração:
  1. Ler linhas fantasma de buffers[0] (linha acima e abaixo da faixa)
  2. Computar nova geração da faixa → escrever em buffers[1][start:end]
  3. barrier.wait()
     └── (uma thread executa _swap: buffers[0] ↔ buffers[1])
     └── (todos os threads são liberados simultaneamente)
  4. Próxima iteração: buffers[0] já é o grid atualizado
```

**Invariante de corretude:** Como cada thread escreve apenas na sua fatia de `buffers[1]` (não há sobreposição de ranges), não há race condition na escrita. A leitura de `buffers[0]` é somente-leitura durante cada geração. O swap acontece antes que qualquer thread inicie a próxima geração. ✓

**Diagrama de timeline:**

```
Thread 0:  [lê ghosts][===compute faixa 0===][barrier.wait()]│[lê ghosts][===compute===]
Thread 1:  [lê ghosts][===compute faixa 1===][barrier.wait()]│[lê ghosts][===compute===]
Thread 2:  [lê ghosts][===compute faixa 2===][barrier.wait()]│[lê ghosts][===compute===]
Thread 3:  [lê ghosts][===compute faixa 3===][barrier.wait()]│[lê ghosts][===compute===]
                                                              ↑
                                                        _swap() executa aqui
```

### 4.3 Versão com processos — Pool.map e IPC por faixas

A versão com processos usa `multiprocessing.Pool` com `pool.map`, que distribui tarefas independentes entre processos filhos. Cada chamada a `pool.map` distribui uma lista de argumentos, um por worker, e coleta os resultados.

Uma diferença fundamental em relação às threads: **processos têm memória isolada**. O grid não pode ser compartilhado diretamente — cada worker precisa receber sua porção via serialização. Para minimizar o volume de dados trafegados, a versão otimizada envia **apenas a faixa com as linhas fantasma** de cada worker (em vez do grid completo):

```
Main process:
  Para cada geração:
    1. Construir strip_with_ghosts para cada worker (inclui ghost rows)
    2. Serializar cada strip (tobytes) → enviar via Pool.map
    3. Coletar resultados (novas faixas) de cada worker
    4. Montar novo grid a partir dos resultados

Worker process (função _worker):
    1. Deserializar strip_with_ghosts (frombuffer)
    2. Aplicar evolve_strip_with_ghosts → nova faixa
    3. Retornar nova faixa ao processo principal
```

O `Pool` é criado **uma única vez** e reutilizado por todas as gerações, evitando o overhead de spawn de novos processos a cada geração.

---

## 5. Comunicação e Coordenação

### 5.1 Linhas fantasma — o mecanismo de fronteira

O conceito central que permite a decomposição do grid em faixas independentes é a **linha fantasma** (*ghost row*). Antes de calcular a geração *t+1*, cada worker precisa conhecer o estado das células imediatamente acima e abaixo de sua faixa na geração *t*. Essas linhas pertencem às faixas vizinhas, mas são copiadas temporariamente para compor o contexto de borda.

```
Faixa do Worker 1 (com linhas fantasma):

  ─────────────────────────────────
  [linha N-1 da Faixa 0]  ← ghost_top (cópia da última linha da faixa acima)
  ─────────────────────────────────
  [linha 0 da Faixa 1]    ← primeira linha real
  [linha 1 da Faixa 1]
   ...
  [linha M-1 da Faixa 1]  ← última linha real
  ─────────────────────────────────
  [linha 0 da Faixa 2]    ← ghost_bottom (cópia da primeira linha da faixa abaixo)
  ─────────────────────────────────
```

Para as faixas nas extremidades do grid (primeira e última), as linhas fantasma são obtidas com **condições de contorno toroidais**: a linha fantasma do topo da primeira faixa é a última linha do grid (como se o grid fosse um cilindro que se dobra), e vice-versa.

### 5.2 Sincronização na versão com threads

Na versão com threads, as linhas fantasma são lidas diretamente de `buffers[0]` (memória compartilhada), sem custo de cópia explícita entre workers — o array NumPy é visível por todas as threads. A única sincronização necessária é o `Barrier` ao final de cada geração, que garante que nenhuma thread avance para a geração *t+2* antes de todas terem terminado a geração *t+1*. Sem o barrier, uma thread rápida poderia sobrescrever `buffers[1]` com dados da geração *t+2* enquanto outra ainda lê de `buffers[0]` para a geração *t+1*.

### 5.3 Comunicação na versão com processos

Na versão com processos, não há memória compartilhada. A comunicação é feita via **IPC (Inter-Process Communication)** gerenciado internamente pelo `multiprocessing.Pool`. O dado trafegado é:

- **Envio (main → worker):** a faixa com linhas fantasma serializada em bytes (`numpy.ndarray.tobytes()`)
- **Retorno (worker → main):** a nova faixa calculada (array NumPy serializado via pickle)

O volume de IPC por geração, com N workers em um grid N×N:

```
Volume ≈ (strip_height + 2) × cols × sizeof(uint8) × n_workers
       ≈ (N/n_workers + 2) × N × 1 byte × n_workers
       ≈ N² + 2N × n_workers bytes
```

Para um grid 2000×2000 com 4 workers: ≈ 4 MB por geração.

### 5.4 O GIL e suas implicações

O Python possui o **Global Interpreter Lock (GIL)**, um mutex interno do interpretador que impede a execução simultânea de bytecode Python em múltiplas threads. Isso significa que, em código Python puro, múltiplas threads não executam realmente em paralelo em CPUs diferentes — elas se revezam.

Contudo, **operações NumPy liberam o GIL** durante a execução de código nativo (C/BLAS/SIMD). Isso permite que threads que executam operações vetorizadas do NumPy se sobreponham parcialmente em tempo real. É por isso que a versão com threads apresenta algum ganho para grids grandes, mesmo sem paralelismo verdadeiro em Python.

Processos separados, por outro lado, têm interpretadores Python independentes, sem GIL compartilhado. Cada processo pode usar um núcleo de CPU completamente de forma independente — o que potencialmente oferece paralelismo real. No entanto, o custo de IPC para transferir dados entre processos compete com esse ganho.

---

## 6. Análise Técnica

### 6.1 Ambiente de execução

- **Sistema operacional:** Linux (WSL2)
- **Processador:** 16 núcleos lógicos disponíveis
- **Python:** 3.12 com NumPy (BLAS/SIMD)
- **Métrica de tempo:** `time.perf_counter()` (alta resolução)
- **Seed aleatória:** 42 (mesmo grid inicial para todas as execuções)

### 6.2 Resultados experimentais

**Grid 500×500 — 100 gerações**

| Versão | Tempo (s) | Speedup |
|---|---|---|
| Sequencial | 0.019 | 1.00× |
| 2 threads | 0.065 | 0.30× |
| 4 threads | 0.152 | 0.13× |
| 8 threads | 0.361 | 0.05× |
| 2 processos | 0.138 | 0.14× |
| 4 processos | 0.104 | 0.19× |
| 8 processos | 0.173 | 0.11× |

**Grid 1000×1000 — 100 gerações**

| Versão | Tempo (s) | Speedup |
|---|---|---|
| Sequencial | 0.077 | 1.00× |
| 2 threads | 0.079 | 0.98× |
| 4 threads | 0.202 | 0.38× |
| 8 threads | 0.381 | 0.20× |
| 2 processos | 0.322 | 0.24× |
| 4 processos | 0.241 | 0.32× |
| 8 processos | 0.305 | 0.25× |

**Grid 2000×2000 — 50 gerações**

| Versão | Tempo (s) | Speedup |
|---|---|---|
| Sequencial | 0.201 | 1.00× |
| 2 threads | 0.137 | **1.47×** |
| 4 threads | 0.133 | **1.51×** |
| 8 threads | 0.248 | 0.81× |
| 2 processos | 0.519 | 0.39× |
| 4 processos | 0.435 | 0.46× |
| 8 processos | 0.458 | 0.44× |

### 6.3 Interpretação dos resultados

**Resultado central:** O speedup positivo só aparece para threads com grids grandes (2000×2000), onde se observa 1.47× com 2 threads e 1.51× com 4 threads. Para todos os outros casos, as versões paralelas são mais lentas que a sequencial.

**Por que a versão sequencial é tão competitiva?**  
A implementação sequencial usa NumPy vetorizado, que internamente utiliza instruções SIMD (SSE/AVX) via BLAS e opera diretamente sobre blocos de memória contíguos. Para um grid de 1000×1000, uma geração completa leva menos de 1ms. O custo de coordenação paralela — criação de barreira, troca de contexto entre threads, serialização de arrays para processos — é comparável ou superior a esse tempo de computação para grids pequenos e médios.

**Por que threads têm desempenho melhor que processos?**  
Threads compartilham memória: as linhas fantasma são lidas diretamente do array compartilhado sem cópia. O único custo de coordenação é o Barrier, que é muito mais barato do que serializar e desserializar arrays entre processos. Para grids grandes, as operações NumPy nas threads liberam o GIL por tempo suficiente para que haja sobreposição real de computação entre threads, gerando speedup positivo.

**Por que processos são mais lentos que o sequencial?**  
Apesar de eliminarem o GIL, os processos introduzem um custo de IPC de ≈4 MB por geração (para grid 2000×2000 com 4 workers). Em 50 gerações, isso equivale a ≈200 MB de dados serializado e transmitido entre processos. O tempo de serialização (`tobytes` + pickle) e a transmissão pelo pipe interno do `multiprocessing` superam o ganho computacional para os tamanhos testados.

**Por que 8 threads é mais lento que 4 threads?**  
Duas razões principais:
1. O overhead de gerenciamento do Barrier cresce com o número de threads.
2. Com mais threads concorrendo pelo cache L3 e pelo barramento de memória, ocorre **contenção de cache** — os dados da faixa de uma thread são constantemente expulsos do cache por outra.

### 6.4 Lei de Amdahl — análise do limite teórico

A Lei de Amdahl estabelece que o speedup máximo de um programa paralelo é limitado pela fração serial:

```
Speedup_máximo = 1 / (f_serial + (1 - f_serial) / N)
```

Onde `f_serial` é a fração do tempo gasto em código não paralelizável e N é o número de workers.

No contexto desta solução, a fração serial inclui:
- A construção das linhas fantasma (executada pelo processo/thread principal)
- O merge do resultado final
- O overhead da barreira (Barrier)
- A serialização de dados (para processos)

Empiricamente, o speedup máximo observado foi 1.51× com 4 threads em grid 2000×2000. Pela Lei de Amdahl, isso implica uma fração serial efetiva de aproximadamente:

```
1.51 = 1 / (f + (1-f)/4)  →  f ≈ 0.55  (55% do tempo é serial)
```

Esse valor reflete o overhead de coordenação e o tempo de sincronização de bordas em relação ao tempo total de computação. Com essa fração serial, o limite assintótico de speedup (N → ∞) é de apenas 1/f ≈ 1.82×, o que explica por que aumentar ainda mais o número de threads não traria ganhos relevantes.

### 6.5 Gargalos identificados

| Gargalo | Impacto | Observação |
|---|---|---|
| IPC de processos | Alto | Serialização de ≈4 MB por geração domina para todos os tamanhos testados |
| Criação e gestão do Barrier | Médio | Custo fixo por geração; relevante para grids pequenos |
| Contenção de cache | Médio | Visível com 8 threads (pior que 4 threads) |
| GIL do Python | Médio | Limita o speedup de threads para operações Python puras |
| Overhead de construção das ghost rows | Baixo | `np.vstack` executa cópia extra por faixa por geração |

### 6.6 Riscos e tolerância a falhas

Em sistemas paralelos baseados em threads e processos Python, os principais riscos operacionais são:

| Risco | Probabilidade | Consequência | Mitigação adotada |
|---|---|---|---|
| Race condition na escrita do grid | Alta (sem controle) | Resultado incorreto silencioso | Double-buffering + Barrier garantem ausência de sobreposição de escrita |
| Thread travada em Barrier | Média | Deadlock — todas as threads bloqueiam indefinidamente | Uso de `barrier.abort()` em produção; aqui não implementado por ser prova de conceito |
| Processo filho morto (crash) | Baixa | `Pool.map` levanta `WorkerLostError` | O `with mp.Pool()` encerra o Pool de forma segura via context manager |
| Inconsistência de leitura sem double-buffer | Alta (sem controle) | Célula calculada com vizinhos de gerações diferentes | Resolvido: leitura sempre de `buffers[0]` (imutável durante a geração) |
| Overflow de uint8 na soma de vizinhos | Nula | — | Máximo possível é 8 vizinhos; uint8 suporta até 255 |

**Sobre tolerância a falhas:** a solução atual não implementa recuperação de falhas (checkpoint/restart), o que é aceitável para uma prova de conceito. Em um sistema de produção que processar grids muito grandes por horas, seria necessário serializar o estado do grid periodicamente para disco, permitindo retomar a partir do último checkpoint em caso de falha de processo ou energia.

### 6.7 Alternativas técnicas avaliadas e descartadas

Durante o projeto, as seguintes alternativas foram consideradas e descartadas com justificativa técnica:

**`scipy.ndimage.convolve` para contagem de vizinhos:**
Seria mais concisa, mas introduz dependência extra e não muda a complexidade algorítmica. A implementação manual com `np.pad` + slicing é igualmente vetorizada, mais transparente pedagogicamente e sem dependências além do NumPy.

**`multiprocessing.shared_memory` em vez de IPC via pipes:**
Permitiria que processos lessem o grid sem serialização, eliminando o overhead de `tobytes`/`frombuffer`. Foi descartada por aumentar significativamente a complexidade de gerenciamento de memória (criação, anexação, liberação explícita de segmentos de memória compartilhada) sem mudar a conclusão do experimento — o gargalo nos grids testados é a granularidade da computação, não apenas a serialização.

**`multiprocessing.Pool` com `initializer` para pré-carregar o grid:**
Permitiria que cada processo mantivesse o grid em memória local entre gerações. Descartada porque exigiria sincronização explícita após cada geração para propagação das atualizações — complexidade de implementação próxima ao MPI, sem o benefício de ter uma biblioteca estabelecida.

**MPI (via `mpi4py`):**
Seria a escolha natural para escalar para múltiplas máquinas. Descartada por estar fora do escopo desta prova de conceito (ambiente single-node) e por exigir infraestrutura de cluster para demonstrar benefícios reais. Mencionada como evolução futura.

**GPU com CuPy ou CUDA:**
O Game of Life é um candidato ideal para GPU (embarassingly parallel, operações sobre arrays). Descartada por indisponibilidade de GPU no ambiente de execução (WSL2). É a evolução de maior potencial de speedup, com ganhos esperados de 10–100× para grids grandes.

**Decomposição por blocos 2D em vez de faixas horizontais:**
Dividiria o grid em blocos N×M em vez de faixas de linhas inteiras. Reduziria o perímetro de borda a ser trocado entre workers, mas aumentaria a complexidade de indexação e o número de ghost rows (4 bordas por bloco em vez de 2). Para o número de workers testados (≤8), a decomposição em faixas é suficiente e mais simples.

### 6.8 Observabilidade

A observabilidade do sistema é provida pelo módulo `benchmark.py`, que instrumenta todas as versões com `time.perf_counter()` — um relógio de alta resolução que não é afetado por ajustes de NTP e é adequado para medir intervalos curtos. As métricas coletadas são:

- **Tempo de execução total** por versão e configuração (tamanho de grid × número de workers)
- **Speedup relativo** calculado em relação ao baseline sequencial: `S = T_seq / T_paralelo`
- **Gráfico de speedup** salvo em `speedup.png`, mostrando curvas de threads e processos comparadas ao ideal linear

Em um sistema de produção, instrumentação adicional seria relevante:
- **Tempo por geração** (não só o total) para detectar degradação ao longo das gerações
- **Uso de CPU por core** para verificar se workers estão efetivamente distribuídos entre núcleos
- **Memória por processo** para monitorar o crescimento de buffers de IPC
- **Latência de sincronização** (tempo gasto em `barrier.wait()`) para quantificar overhead de coordenação isoladamente

O visualizador (`visualizer.py`) oferece observabilidade qualitativa: exibe o número de geração em tempo real, permitindo verificar visualmente que a simulação progride corretamente e que não há artefatos de borda causados por sincronização incorreta de ghost rows.

### 6.9 Trade-offs

**Threads vs. Processos:**  
Threads têm menor overhead de comunicação (memória compartilhada) mas sofrem com o GIL. Processos eliminam o GIL mas pagam custo de IPC. Para operações NumPy CPU-bound em Python, threads superam processos quando o grid é suficientemente grande para que o benefício da paralelização NumPy (que libera o GIL) supere o custo da sincronização.

**Número de workers:**  
Mais workers não implica mais speedup. O ponto ótimo observado foi 4 threads para grids 2000×2000. Além desse ponto, o overhead de coordenação e a contenção de cache superam o ganho computacional.

**Tamanho do grid:**  
O breakeven point (onde o paralelo supera o sequencial) está em torno de 2000×2000 para threads. Para grids menores, o sequencial sempre vence. Isso demonstra que a paralelização só compensa quando o volume de computação é suficientemente grande para amortizar o overhead de coordenação.

---

## 7. Implementação e Simulação

### 7.1 Estrutura do código

O projeto está implementado em Python 3.12 com as seguintes dependências:

```
numpy       # operações vetorizadas sobre arrays
matplotlib  # geração do gráfico de speedup
pygame      # visualização interativa em tempo real
```

A corretude das três versões foi verificada por comparação de resultados: dado o mesmo grid inicial e a mesma semente aleatória, as três versões produzem exatamente o mesmo grid após qualquer número de gerações. Os testes incluem casos com 1 worker, com número de workers que não divide exatamente o número de linhas (e.g., 3 workers para 100 linhas), e com bordas toroidais.

### 7.2 Interface de uso

O projeto expõe uma CLI com dois comandos:

```bash
# Ativar ambiente virtual
source venv/bin/activate

# Rodar benchmark completo (gera speedup.png)
python main.py benchmark --sizes 500 1000 2000 --workers 2 4 8 --generations 100

# Visualizar a simulação em tempo real
python main.py visualize --rows 150 --cols 200
```

### 7.3 Visualizador

O visualizador usa `pygame` com renderização via `surfarray`, mapeando diretamente o array NumPy para uma superfície de pixels. As células vivas são exibidas em verde sobre fundo escuro. O usuário pode pausar (SPACE), reiniciar com novo grid aleatório (R) e sair (ESC ou Q). A taxa é fixada em 20 FPS.

A renderização usa `pygame.transform.scale` sobre uma superfície de tamanho do grid (1 pixel por célula), escalada pelo fator `CELL` (4 por padrão). Isso é mais eficiente do que desenhar N² retângulos individuais.

### 7.4 Simulação de uma troca de linhas fantasma

Para ilustrar concretamente a sincronização de bordas, considere um grid 6×6 dividido entre 2 workers:

```
Antes da troca:
  Worker 0 possui: linhas 0–2
  Worker 1 possui: linhas 3–5

Ghost rows adicionadas:
  Worker 0 processa: [linha 5 (ghost)] + [linhas 0–2] + [linha 3 (ghost)]
  Worker 1 processa: [linha 2 (ghost)] + [linhas 3–5] + [linha 0 (ghost)]

As linhas 0 e 5 são trocadas entre workers (wrap toroidal das extremidades).
```

---

## 8. Conclusão

Este trabalho implementou e analisou três versões do Jogo da Vida de Conway: sequencial, paralela com threads e paralela com processos. A solução demonstra concretamente como a decomposição por domínio e o uso de linhas fantasma permitem paralelizar uma simulação celular com sincronização mínima entre workers.

**Principais aprendizados:**

1. **Paralelismo não é sempre sinônimo de desempenho.** A versão sequencial com NumPy vetorizado é altamente competitiva porque a computação por célula é muito leve (operações SIMD em C). O overhead de coordenação paralela só é amortizado em grids suficientemente grandes.

2. **O GIL do Python é uma restrição real, mas contornável.** Threads com operações NumPy conseguem algum paralelismo porque o GIL é liberado durante o processamento de arrays em C. O speedup máximo observado foi 1.51× com 4 threads em grid 2000×2000 — modesto, mas real.

3. **IPC domina o custo de processos para computações rápidas.** A serialização de ≈4 MB por geração torna a versão com processos mais lenta que o sequencial em todos os tamanhos testados. Isso ilustra o trade-off fundamental entre isolamento de memória e custo de comunicação.

4. **A Lei de Amdahl se manifesta empiricamente.** A fração serial efetiva estimada de ≈55% limita o speedup máximo a ≈1.82× independentemente do número de workers — o que explica por que 8 threads é pior que 4 threads, e não melhor.

**Possibilidades de evolução:**

- **Implementação em C com pthreads:** Elimina o GIL e o overhead do interpretador Python, permitindo speedup proporcional ao número de núcleos.
- **Uso de GPU com CUDA/OpenCL:** A independência de dados por geração é ideal para paralelismo massivo em GPU, onde milhares de threads podem processar o grid simultaneamente.
- **Versão distribuída com sockets ou MPI:** Particionar o grid entre múltiplas máquinas, com troca de linhas fantasma via rede, escalando para grids que não cabem na memória de um único nó.
- **Comunicação assíncrona de ghost rows:** Em vez de sincronização global por geração, usar comunicação assíncrona para sobrepor o cálculo das células internas com a troca das bordas, reduzindo o tempo de sincronização.
- **Otimização de IPC com memória compartilhada:** Substituir a serialização por `multiprocessing.shared_memory`, eliminando o custo de cópia e permitindo que processos acessem diretamente regiões do grid sem serialização.

Em síntese, o trabalho demonstrou que a decisão entre threads e processos não é trivial e depende criticamente da relação entre o custo de computação e o custo de comunicação — um dos trade-offs centrais em qualquer sistema paralelo ou distribuído.

---

*Ambiente:* Python 3.12, NumPy, Matplotlib, Pygame — `source venv/bin/activate`
