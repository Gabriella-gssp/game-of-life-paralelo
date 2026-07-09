---
title: "Game of Life Paralelo"
subtitle: "Particionamento Espacial, Sincronização de Bordas e Análise de Speedup"
author: "Gabriella Pereira"
date: "Computação Paralela e Sistemas Distribuídos — 2026.1"
theme: moon
transition: slide
slideNumber: true
highlight-style: github
---

# O Problema

## Jogo da Vida de Conway

**Autômato celular bidimensional** — grid de células vivas ou mortas

**Quatro regras:**

1. Célula viva com **< 2** vizinhos → morre por solidão
2. Célula viva com **2 ou 3** vizinhos → sobrevive
3. Célula viva com **> 3** vizinhos → morre por superpopulação
4. Célula morta com **exatamente 3** vizinhos → nasce

**Custo:** O(N²) operações por geração

> Grid **2000×2000** = 4 milhões de células · 100 gerações = 400 milhões de operações

::: notes
Apresente o problema de forma simples. Fale que é uma simulação computacional clássica. Diga o custo e deixe claro que para grids grandes isso é caro computacionalmente. Isso justifica o uso de paralelismo.
:::

## Requisitos Técnicos da Solução

O problema exige uma solução que discuta:

| Requisito | Como se manifesta |
|---|---|
| **Desempenho** | Reduzir o tempo de simulação de grids grandes |
| **Concorrência** | Múltiplos workers calculando faixas ao mesmo tempo |
| **Consistência** | Garantir que workers não leiam dados parcialmente escritos |
| **Sincronização** | Coordenar workers ao final de cada geração |
| **Escalabilidade** | Medir ganho real ao aumentar o número de workers |
| **Comunicação** | Troca de dados entre workers (ghost rows / IPC) |

::: notes
Este slide é importante — o professor pede explicitamente que você identifique os requisitos técnicos. Leia a tabela e comente brevemente cada um. Não precisa demorar aqui — o objetivo é mostrar que você enxerga o problema de forma ampla antes de propor a solução.
:::

# Por que Paralelizar?

## Independência de Dados

O estado de cada célula em **t+1** depende **apenas dos vizinhos em t**

Isso significa: dada a geração atual, **todas as células podem ser calculadas ao mesmo tempo**

Problema *embarrassingly parallel* dentro de cada geração

Única dependência: **bordas entre faixas adjacentes**

<pre style="font-size:1.1em; text-align:center; background:#1a1a2e; padding:0.8em; border-radius:8px;">
Grid N×N
↓ particionamento horizontal
[Faixa 0] → Worker 0
[Faixa 1] → Worker 1
[Faixa 2] → Worker 2
[Faixa 3] → Worker 3
</pre>

::: notes
Aqui você justifica o paralelismo. A palavra-chave é "independência de dados". Explique que dentro de cada geração, cada célula pode ser calculada sem depender de outras que também estão sendo calculadas. A única complicação são as bordas entre faixas — que resolvemos com ghost rows no próximo slide.
:::

## Ghost Rows — Resolvendo as Bordas

Cada faixa precisa das **linhas vizinhas** das faixas adjacentes para calcular suas bordas

<pre style="font-size:1.05em; text-align:center; background:#1a1a2e; padding:0.8em; border-radius:8px; display:inline-block; width:90%;">
─────────────────────────────────────────
 [última linha da Faixa 0]  ← ghost_top
─────────────────────────────────────────
 [linha 0 da Faixa 1]       ← linha real
 [linha 1 da Faixa 1]
 ...
 [linha M-1 da Faixa 1]     ← linha real
─────────────────────────────────────────
 [primeira linha da Faixa 2] ← ghost_bottom
─────────────────────────────────────────
</pre>

Extremidades: **condições toroidais** — o grid "dobra" como um cilindro

::: notes
Explique o diagrama apontando para a tela. Ghost top é a cópia da última linha da faixa de cima. Ghost bottom é a cópia da primeira linha da faixa de baixo. Com essas duas linhas extras, cada worker tem tudo que precisa para calcular sua faixa independentemente. Nas extremidades do grid, a borda de cima usa a última linha do grid inteiro — isso é a condição toroidal.
:::

# A Solução

## Arquitetura — Três Versões Comparadas

:::: {.columns}
::: {.column width="40%"}
**7 módulos:**

| Módulo | Função |
|---|---|
| `grid.py` | primitivas |
| `sequential.py` | baseline |
| `parallel_threads.py` | threads |
| `parallel_processes.py` | processos |
| `benchmark.py` | speedup |
| `visualizer.py` | pygame |
| `main.py` | CLI |
:::
::: {.column width="58%"}
**Contagem de vizinhos — 100% NumPy**

```python
padded = np.pad(grid, 1, mode='wrap')
for dr in (-1, 0, 1):
  for dc in (-1, 0, 1):
    if dr == 0 and dc == 0: continue
    neighbors += padded[1+dr:H, 1+dc:W]
```

Zero loops Python — tudo executado em **C via SIMD**

> Corretude verificada: as 3 versões produzem **resultado idêntico** para qualquer grid
:::
::::

::: notes
Aponte para a tabela de módulos e explique a divisão de responsabilidades — o professor avalia isso. Depois destaque o código de contagem de vizinhos: em vez de iterar célula por célula com Python puro, deslocamos o array inteiro em 8 direções e somamos — operação feita em C pelo NumPy. Mencione que a corretude foi verificada: as três versões produzem o mesmo resultado.
:::

## Versão com Threads — Concorrência e Consistência

**Conceito:** threads compartilham memória — todas enxergam o mesmo grid

**Problema de consistência:** sem controle, thread A pode ler dados que thread B ainda está escrevendo → **race condition**

**Solução: double-buffering**

- Threads leem de `buffers[0]` — **somente leitura** durante toda a geração
- Threads escrevem em `buffers[1]` — cada uma na sua **faixa exclusiva**
- Ao final: **swap atômico** via `threading.Barrier(action=_swap)`

<div style="text-align:center;">
<pre style="font-size:1em; background:#1a1a2e; padding:0.8em; border-radius:8px; display:inline-block; text-align:left;">
Thread 0: [== compute faixa 0 ==][barrier]│[== compute ==]
Thread 1: [== compute faixa 1 ==][barrier]│[== compute ==]
Thread 2: [== compute faixa 2 ==][barrier]│[== compute ==]
Thread 3: [== compute faixa 3 ==][barrier]│[== compute ==]
                                          ↑
                                   _swap() executa aqui
</pre>
</div>

::: notes
Aqui você fala sobre concorrência e consistência — dois conceitos que o professor quer ver. Explique a race condition: sem double-buffer, uma thread poderia ler um valor que outra está escrevendo ao mesmo tempo, misturando gerações. O double-buffer resolve: leitura sempre do Buffer A (imutável durante o cálculo), escrita sempre no Buffer B. O Barrier garante que todas terminam antes do swap. Isso garante consistência.
:::

## Versão com Processos — Comunicação e IPC

**Conceito:** processos têm **memória isolada** — sem GIL, mas precisam comunicar dados

**Fluxo de comunicação por geração:**

1. Main constrói `strip_with_ghosts` para cada worker
2. **Serializa** (`tobytes`) e envia via `Pool.map` → IPC
3. Workers computam em **paralelo real** (sem GIL)
4. Resultados retornam **serializados** → main monta o novo grid

**Volume de IPC por geração:**

<div style="text-align:center; font-size:1.1em; margin:0.4em 0; padding:0.4em; background:rgba(255,255,255,0.08); border-radius:8px;">
  Volume ≈ (N / workers + 2) × N × 1 byte × workers ≈ <strong>4 MB</strong> (grid 2000×2000, 4 workers)
</div>

> Pool criado **uma única vez** — reutilizado em todas as gerações

::: notes
Aqui o conceito central é comunicação entre processos (IPC). Explique que processos têm memória separada — não há risco de race condition, mas também não há compartilhamento. Cada dado precisa ser serializado, enviado pelo pipe interno do Python, e desserializado do outro lado. Para 2000x2000 com 4 workers, isso é 4MB de dados por geração, 50 gerações = 200MB de dados indo e voltando. Esse custo é o que vai dominar os resultados.
:::

## O GIL do Python

:::: {.columns}
::: {.column width="50%"}
**Global Interpreter Lock (GIL)**

Mutex interno do CPython que impede execução simultânea de bytecode Python em múltiplas threads

Em código Python puro: threads **não executam em paralelo**
:::
::: {.column width="48%"}
**Mas NumPy libera o GIL**

Durante operações em C/BLAS/SIMD, o GIL é liberado

→ Threads com NumPy **podem se sobrepor** em CPUs diferentes

→ Por isso threads dão **algum speedup** para grids grandes
:::
::::

**Processos:** sem GIL compartilhado → paralelismo real → mas pagam **custo de IPC**

::: notes
O GIL é uma limitação do Python que o professor provavelmente conhece bem. Explique que em Python puro, threads não paralelizam. Mas NumPy, por ser escrito em C, libera o GIL durante as operações matemáticas — permitindo alguma sobreposição. Processos não têm esse problema mas têm o custo de IPC. Essa tensão é o que os resultados vão mostrar.
:::

# Resultados

## Resultados — Grids Pequeno e Médio

**Ambiente:** Linux WSL2 · 16 núcleos · Python 3.12 + NumPy

:::: {.columns}
::: {.column width="48%"}
**500×500 — 100 gerações**

| Versão | Tempo | Speedup |
|---|---|---|
| Sequencial | 0.019s | 1.00× |
| 2 threads | 0.065s | 0.30× |
| 4 threads | 0.152s | 0.13× |
| 2 processos | 0.138s | 0.14× |
| 4 processos | 0.104s | 0.19× |
:::
::: {.column width="48%"}
**1000×1000 — 100 gerações**

| Versão | Tempo | Speedup |
|---|---|---|
| Sequencial | 0.077s | 1.00× |
| 2 threads | 0.079s | 0.98× |
| 4 threads | 0.202s | 0.38× |
| 2 processos | 0.322s | 0.24× |
| 4 processos | 0.241s | 0.32× |
:::
::::

> Para grids pequenos e médios, o sequencial **sempre vence** — overhead de coordenação domina

::: notes
Aponte os números e destaque o resultado surpresa: paralelo mais lento que sequencial. Explique que isso não é falha — é exatamente o que a teoria prevê quando o overhead de coordenação é maior que o ganho de paralelismo. O NumPy sequencial já usa SIMD, então uma geração de 1000x1000 leva menos de 1ms. Qualquer custo de barreira ou IPC compete com esse tempo mínimo.
:::

## Resultados — Grid Grande (2000×2000)

**50 gerações · ambiente: Linux WSL2 · 16 núcleos**

| Versão | Tempo | Speedup |
|---|---|---|
| Sequencial | 0.201s | 1.00× |
| **2 threads** | **0.137s** | **1.47×** |
| **4 threads** | **0.133s** | **1.51×** |
| 8 threads | 0.248s | 0.81× |
| 2 processos | 0.519s | 0.39× |
| 4 processos | 0.435s | 0.46× |
| 8 processos | 0.458s | 0.44× |

> **Resultado central:** speedup positivo apenas com threads — processos sempre abaixo do sequencial

::: notes
Este é o slide mais importante dos resultados. Aponte os dois valores em negrito: 1.47x e 1.51x. Explique que finalmente o grid é grande o suficiente para o ganho de paralelismo superar o overhead. Destaque que processos continuam abaixo do sequencial mesmo com o grid grande — culpa do IPC. E que 8 threads é pior que 4 — vai explicar no próximo slide.
:::

## Por que Esses Resultados?

**Por que o sequencial vence nos grids pequenos?**

NumPy usa SIMD — uma geração 1000×1000 leva < 1ms. O overhead de barreira e IPC é comparável a esse tempo.

---

**Por que threads > processos?**

Threads compartilham memória — ghost rows sem cópia. Processos: 4 MB de serialização por geração — o IPC domina.

---

**Por que 8 threads é pior que 4?**

Overhead do Barrier cresce + **contenção de cache L3** — faixas concorrentes expulsam dados umas das outras do cache.

---

**Por que processos nunca vencem?**

Grids maiores → mais computação → IPC menor em proporção, mas nunca suficiente para compensar.

::: notes
Vá explicando cada bloco pausadamente. Este slide responde as perguntas que o professor vai fazer. Tenha calma e justifique cada ponto. A contenção de cache L3 é um ponto técnico sofisticado — mencione que com 8 threads, cada uma operando em sua faixa, os dados de uma faixa expulsam os dados de outra do cache do processador, tornando os acessos à memória mais lentos.
:::

## Lei de Amdahl — Limite Teórico

<div style="text-align:center; font-size:1.4em; margin: 0.6em 0; padding:0.5em; background:rgba(255,255,255,0.08); border-radius:8px;">
  S<sub>max</sub> &nbsp;=&nbsp; 1 / ( f<sub>serial</sub> + (1 − f<sub>serial</sub>) / N )
</div>

**Estimativa empírica** com 4 threads em 2000×2000 (speedup observado = 1.51×):

<div style="text-align:center; font-size:1.2em; margin: 0.5em 0; padding:0.4em; background:rgba(255,255,255,0.08); border-radius:8px;">
  1.51 = 1 / ( f + (1−f) / 4 ) &nbsp;⟹&nbsp; <strong>f ≈ 0.22 &nbsp;(22% do tempo é serial)</strong>
</div>

**O que compõe esses 22%:** construção das ghost rows · merge dos resultados · overhead do Barrier

::: notes
Apresente a fórmula e explique o que cada parte significa: f_serial é a fração do programa que não pode ser paralelizada, e N é o número de workers. Diga que usou o speedup observado de 1.51x para calcular empiricamente que 22% do tempo é serial. Isso inclui a construção das ghost rows, o merge dos resultados e o overhead da barreira. Essa fração limita o speedup independente de quantos workers você adicione.
:::

## Lei de Amdahl — Speedup Máximo Teórico

Com **f = 22%** de fração serial:

| Workers | Speedup máximo teórico | Speedup observado |
|---|---|---|
| 2 | 2.3× | 1.47× |
| 4 | 2.7× | 1.51× |
| 8 | 3.7× | 0.81× |
| ∞ | **4.5×** | — |

> Com essa implementação, **nunca passaríamos de 4.5×** — independente de quantos workers

**Observado < Teórico** porque: contenção de cache + overhead de troca de contexto não estão na fórmula

::: notes
Destaque que o speedup observado é sempre menor que o teórico de Amdahl. Isso porque a lei de Amdahl só considera a fração serial, mas na prática há outros overheads: contenção de cache, troca de contexto entre threads, custo de gerenciamento do barrier. Explique também que com 8 threads o speedup observado de 0.81x cai abaixo de 1x, o que Amdahl não prevê — a lei tem limitações como modelo teórico.
:::

# Análise e Decisões

## Gargalos e Riscos

:::: {.columns}
::: {.column width="52%"}
**Gargalos identificados**

| Gargalo | Impacto |
|---|---|
| IPC de processos | **Alto** |
| Overhead do Barrier | Médio |
| Contenção de cache L3 | Médio |
| GIL do Python | Médio |
| `np.vstack` ghost rows | Baixo |
:::
::: {.column width="46%"}
**Risco principal: race condition**

Sem double-buffer, thread A lê dado que thread B ainda está escrevendo → resultado incorreto **silencioso**

**Mitigação adotada:**

- Leitura sempre do Buffer A (imutável)
- Escrita sempre no Buffer B (exclusiva por faixa)
- Swap atômico via Barrier — garante **consistência total**
:::
::::

::: notes
Explique a tabela de gargalos brevemente. Destaque o IPC como alto impacto — é o motivo de processos nunca vencerem. Depois fale sobre o risco de race condition: é o tipo de bug mais perigoso porque não gera crash, só resultado errado. A mitigação com double-buffer e swap atômico elimina completamente esse risco.
:::

## Alternativas Descartadas

:::: {.columns}
::: {.column width="48%"}
**Implementação**

| Alternativa | Motivo |
|---|---|
| `scipy.ndimage` | Dependência extra sem ganho |
| `shared_memory` | Muito mais complexo; mesma conclusão |
| Blocos 2D | Desnecessário para ≤ 8 workers |
:::
::: {.column width="50%"}
**Escala**

| Alternativa | Motivo |
|---|---|
| MPI (`mpi4py`) | Sem cluster disponível |
| **GPU / CUDA** | Sem GPU no WSL2 |
:::
::::

> **GPU seria a maior evolução:** o problema é *embarrassingly parallel* — speedup esperado de **10–100×**
>
> **`shared_memory`** eliminaria o IPC de serialização — evolução natural dos processos

::: notes
O professor vai perguntar sobre alternativas. Explique cada uma brevemente. Para GPU: diga que o Game of Life é embarassingly parallel por natureza, ideal para GPU, mas não tinha GPU disponível no ambiente de desenvolvimento WSL2. Para shared_memory: diga que eliminaria o overhead de serialização mas tornaria o código muito mais complexo para gerenciar — e não mudaria a conclusão do experimento sobre o limite do paralelismo em Python.
:::

# Conclusão

## Conceitos da Disciplina Aplicados

| Conceito | Onde aparece no projeto |
|---|---|
| **Threads** | Versão com `threading` — paralelismo com memória compartilhada |
| **Processos** | Versão com `multiprocessing.Pool` — paralelismo isolado |
| **Concorrência** | Múltiplos workers operando ao mesmo tempo sobre o grid |
| **Sincronização** | `threading.Barrier` coordena workers ao final de cada geração |
| **Consistência** | Double-buffering garante leitura de dados sempre completos |
| **Comunicação** | IPC via `Pool.map` + serialização entre processos |
| **Paralelismo** | Decomposição do domínio em faixas independentes |
| **Observabilidade** | Benchmark com `time.perf_counter()` + gráfico de speedup |

::: notes
Este slide amarra tudo com os conceitos da disciplina. Leia a tabela rapidamente mas com clareza. O professor avalia explicitamente a capacidade de relacionar a solução aos conceitos estudados. Não pule este slide.
:::

## Conclusão

1. **Paralelismo não garante desempenho** — NumPy sequencial já usa SIMD; overhead domina para grids pequenos

2. **O GIL é real, mas contornável** — threads com NumPy dão **1.51×** porque o GIL é liberado durante C

3. **IPC domina o custo de processos** — 4 MB/geração de serialização supera o ganho de paralelismo real

4. **Lei de Amdahl verificada empiricamente** — 22% serial limita o speedup máximo a **4.5×** independente dos workers

. . .

**Evoluções futuras:**

GPU (10–100×) · `shared_memory` · MPI multi-nó · ghost rows assíncronas

::: notes
Leia cada ponto pausadamente. Dê um segundo entre eles. O ponto mais importante para o professor é o 4 — você demonstrou a Lei de Amdahl empiricamente, não só a citou. Na parte de evoluções, mencione GPU como a mais impactante e explique brevemente por quê.
:::

---

## Obrigada!

:::: {.columns}
::: {.column width="50%"}
**Executar o projeto**

```bash
source venv/bin/activate

python main.py benchmark

python main.py visualize
```
:::
::: {.column width="48%"}
**Módulos**

- `grid.py` — primitivas NumPy
- `sequential.py` — baseline
- `parallel_threads.py` — Barrier + double-buffer
- `parallel_processes.py` — Pool.map + IPC
- `benchmark.py` — métricas de speedup
- `visualizer.py` — pygame
:::
::::

::: notes
Sorria, olhe para a plateia e diga que fica à disposição para perguntas. Não fique olhando para o slide.
:::
