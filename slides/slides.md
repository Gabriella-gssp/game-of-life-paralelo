---
title: "Game of Life Paralelo"
subtitle: "Particionamento Espacial, Sincronização de Bordas e Análise de Speedup"
author: "Gabriella Pereira"
institute: "Computação Paralela e Sistemas Distribuídos — 2026.1"
date: "Junho 2026"
theme: "Madrid"
colortheme: "dolphin"
fonttheme: "professionalfonts"
fontsize: 11pt
aspectratio: 169
lang: pt-BR
header-includes: []
---

## Agenda

\tableofcontents

# O Problema

## O Jogo da Vida de Conway

\textbf{Autômato celular bidimensional} — grid de células vivas (1) ou mortas (0)

\medskip
\textbf{Quatro regras simples:}

\begin{enumerate}
  \item Célula viva com $< 2$ vizinhos \textbf{morre} (solidão)
  \item Célula viva com $2$ ou $3$ vizinhos \textbf{sobrevive}
  \item Célula viva com $> 3$ vizinhos \textbf{morre} (superpopulação)
  \item Célula morta com exatamente $3$ vizinhos \textbf{nasce}
\end{enumerate}

\medskip
\textbf{Custo computacional:} $O(N^2)$ operações por geração

\medskip
\begin{block}{Por que isso importa?}
Grid de $2000 \times 2000$ = \textbf{4 milhões de células} por geração. Em 100 gerações = 400 milhões de operações.
\end{block}

# Por que Paralelizar?

## Propriedade Fundamental: Independência de Dados

\textbf{Cada célula na geração $t+1$ depende apenas dos vizinhos em $t$}

\medskip
Isso significa: dada a geração atual, \textbf{todas as células podem ser calculadas ao mesmo tempo}

\medskip
\begin{columns}
\begin{column}{0.5\textwidth}
\textbf{Classificação:}\\
\medskip
Problema \textit{embarrassingly parallel} dentro de cada geração
\medskip

Única dependência: \textbf{bordas entre faixas adjacentes}
\end{column}
\begin{column}{0.5\textwidth}
\begin{block}{Decomposição por domínio}
\small
\texttt{Grid N×N}\\
\texttt{↓ dividir em faixas}\\
\texttt{[Faixa 0 → Worker 0]}\\
\texttt{[Faixa 1 → Worker 1]}\\
\texttt{[Faixa 2 → Worker 2]}\\
\texttt{[Faixa 3 → Worker 3]}
\end{block}
\end{column}
\end{columns}

## Ghost Rows — Resolvendo as Bordas

Cada faixa precisa das \textbf{linhas vizinhas} das faixas adjacentes para calcular suas bordas

\medskip
\begin{block}{Solução: Linhas Fantasma (Ghost Rows)}
\small
\texttt{──────────────────────────────────}\\
\texttt{[última linha da Faixa 0] ← ghost\_top}\\
\texttt{──────────────────────────────────}\\
\texttt{[linha 0 da Faixa 1]   ← linha real}\\
\texttt{[linha 1 da Faixa 1]}\\
\texttt{...}\\
\texttt{[linha M-1 da Faixa 1] ← linha real}\\
\texttt{──────────────────────────────────}\\
\texttt{[primeira linha da Faixa 2] ← ghost\_bottom}\\
\texttt{──────────────────────────────────}
\end{block}

\medskip
\small Extremidades: condições de contorno \textbf{toroidais} (o grid "dobra" como um cilindro)

# A Solução

## Arquitetura — Três Versões Comparadas

\begin{columns}
\begin{column}{0.38\textwidth}
\textbf{7 módulos:}\\
\medskip
\small
\texttt{grid.py}\\
\quad primitivas compartilhadas\\
\texttt{sequential.py}\\
\quad baseline\\
\texttt{parallel\_threads.py}\\
\quad threads + Barrier\\
\texttt{parallel\_processes.py}\\
\quad Pool.map + IPC\\
\texttt{benchmark.py}\\
\quad mede speedup\\
\texttt{visualizer.py}\\
\quad pygame\\
\texttt{main.py}\\
\quad CLI
\end{column}
\begin{column}{0.58\textwidth}
\begin{block}{Objetivo do experimento}
Comparar as três versões com os \textbf{mesmos resultados} (corretude verificada) para medir o ganho real de cada modelo de paralelismo
\end{block}
\medskip
\begin{block}{Contagem de vizinhos — NumPy vetorizado}
\small
\texttt{padded = np.pad(grid, 1, mode='wrap')}\\
\texttt{neighbors += padded[1+dr:H, 1+dc:W]}\\
\medskip
Zero loops Python — tudo em C via SIMD
\end{block}
\end{column}
\end{columns}

## Versão com Threads — Double-Buffer e Barrier

\textbf{Problema:} threads não podem ler e escrever no mesmo grid simultaneamente

\medskip
\textbf{Solução: Double-buffering}

- Threads leem de \texttt{buffers[0]} (somente leitura)
- Threads escrevem em \texttt{buffers[1]} (cada uma na sua faixa — sem sobreposição)
- Ao final de cada geração: swap atômico via \texttt{threading.Barrier(action=\_swap)}

\medskip
\begin{block}{Timeline de execução}
\small
\texttt{Thread 0: [compute faixa 0][barrier]|[compute faixa 0]...}\\
\texttt{Thread 1: [compute faixa 1][barrier]|[compute faixa 1]...}\\
\texttt{Thread 2: [compute faixa 2][barrier]|[compute faixa 2]...}\\
\texttt{\qquad\qquad\qquad\qquad\qquad\qquad\qquad ↑ swap acontece aqui}
\end{block}

\medskip
\small \textbf{Invariante:} sem race condition — cada thread escreve em range exclusivo

## Versão com Processos — Pool.map e IPC

\textbf{Diferença fundamental:} processos têm \textbf{memória isolada} — dados precisam ser transferidos

\medskip
\begin{columns}
\begin{column}{0.48\textwidth}
\textbf{Fluxo por geração:}
\begin{enumerate}
\small
  \item Construir strip + ghost rows para cada worker
  \item Serializar (\texttt{tobytes}) e enviar via \texttt{Pool.map}
  \item Workers computam em paralelo
  \item Coletar resultados e montar novo grid
\end{enumerate}
\end{column}
\begin{column}{0.48\textwidth}
\begin{block}{Otimização de IPC}
\small
Envia \textbf{só a faixa + ghost rows} de cada worker, não o grid inteiro

\medskip
$\approx N^2 + 2N \times n\_workers$ bytes/geração

Para 2000×2000 com 4 workers:\\
$\approx$ \textbf{4 MB por geração}
\end{block}
\end{column}
\end{columns}

\medskip
\small Pool criado \textbf{uma única vez} — reutilizado em todas as gerações

## O GIL do Python — Efeito nas Threads

\begin{columns}
\begin{column}{0.5\textwidth}
\textbf{Global Interpreter Lock (GIL):}\\
\medskip
Mutex interno do CPython que impede execução simultânea de bytecode Python em múltiplas threads

\medskip
\textbf{Consequência:} threads Python não executam em paralelo em operações puras Python
\end{column}
\begin{column}{0.48\textwidth}
\begin{alertblock}{Mas...}
\textbf{NumPy libera o GIL} durante operações nativas (C/BLAS/SIMD)

\medskip
Threads com NumPy podem se sobrepor realmente em CPUs diferentes
\end{alertblock}
\end{column}
\end{columns}

\medskip
\begin{block}{Implicação para o experimento}
Threads podem dar algum speedup com NumPy, mas processos têm paralismo real porém pagam IPC
\end{block}

# Resultados

## Resultados Experimentais

\textbf{Ambiente:} Linux WSL2, 16 núcleos, Python 3.12 + NumPy

\medskip
\begin{columns}
\begin{column}{0.32\textwidth}
\begin{block}{\small Grid 500×500 — 100 gen}
\tiny
\begin{tabular}{lr}
\textbf{Versão} & \textbf{Speedup} \\
\hline
Sequencial & 1.00× \\
2 threads & 0.30× \\
4 threads & 0.13× \\
2 processos & 0.14× \\
4 processos & 0.19× \\
\end{tabular}
\end{block}
\end{column}
\begin{column}{0.32\textwidth}
\begin{block}{\small Grid 1000×1000 — 100 gen}
\tiny
\begin{tabular}{lr}
\textbf{Versão} & \textbf{Speedup} \\
\hline
Sequencial & 1.00× \\
2 threads & 0.98× \\
4 threads & 0.38× \\
2 processos & 0.24× \\
4 processos & 0.32× \\
\end{tabular}
\end{block}
\end{column}
\begin{column}{0.32\textwidth}
\begin{exampleblock}{\small Grid 2000×2000 — 50 gen}
\tiny
\begin{tabular}{lr}
\textbf{Versão} & \textbf{Speedup} \\
\hline
Sequencial & 1.00× \\
\textbf{2 threads} & \textbf{1.47×} \\
\textbf{4 threads} & \textbf{1.51×} \\
8 threads & 0.81× \\
2 processos & 0.39× \\
4 processos & 0.46× \\
\end{tabular}
\end{exampleblock}
\end{column}
\end{columns}

\medskip
\begin{alertblock}{Resultado central}
Speedup positivo aparece \textbf{apenas} para threads em grid 2000×2000. Processos sempre abaixo do sequencial.
\end{alertblock}

## Por que Esses Resultados?

\textbf{Por que o sequencial é tão competitivo?}

NumPy já é vetorizado via SIMD — uma geração 1000×1000 leva menos de \textbf{1ms}. Qualquer overhead de coordenação compete com esse tempo.

\medskip
\textbf{Por que threads $>$ processos?}

Threads: ghost rows lidas da memória compartilhada, sem cópia. Processos: 4 MB de IPC por geração via pipe — serialização domina.

\medskip
\textbf{Por que 8 threads $<$ 4 threads?}

\begin{enumerate}
  \item Overhead do Barrier cresce com número de threads
  \item \textbf{Contenção de cache L3:} faixas de threads diferentes expulsam dados umas das outras do cache
\end{enumerate}

\medskip
\textbf{Por que processos melhoram com grid maior mas nunca vencem?}

Grids maiores $\Rightarrow$ mais computação $\Rightarrow$ IPC proporcionalmente menor, mas nunca suficiente para compensar

## Lei de Amdahl — Limite Teórico

$$S_{max} = \frac{1}{f_{serial} + \frac{1 - f_{serial}}{N}}$$

Onde $f_{serial}$ é a fração do tempo gasto em código serial e $N$ é o número de workers

\medskip
\textbf{Estimativa empírica da fração serial:}

$$1.51 = \frac{1}{f + \frac{1-f}{4}} \implies f \approx 0.22 \quad (22\%)$$

\medskip
\begin{columns}
\begin{column}{0.5\textwidth}
\textbf{O que compõe os 22\% serial:}
\begin{itemize}
  \item Construção das ghost rows
  \item Merge dos resultados
  \item Overhead do Barrier
\end{itemize}
\end{column}
\begin{column}{0.46\textwidth}
\begin{block}{Speedup máximo teórico}
Com $f = 22\%$:
\begin{itemize}
  \item $N=4$: $S_{max} \approx 2.7\times$
  \item $N=8$: $S_{max} \approx 3.7\times$
  \item $N=\infty$: $S_{max} \approx 4.5\times$
\end{itemize}
\end{block}
\end{column}
\end{columns}

# Análise e Decisões

## Gargalos Identificados

\begin{columns}
\begin{column}{0.55\textwidth}
\begin{tabular}{lll}
\textbf{Gargalo} & \textbf{Impacto} \\
\hline
IPC de processos & Alto \\
Barrier overhead & Médio \\
Contenção de cache & Médio \\
GIL do Python & Médio \\
np.vstack ghost rows & Baixo \\
\end{tabular}
\end{column}
\begin{column}{0.42\textwidth}
\begin{alertblock}{Risco principal}
\textbf{Race condition} sem double-buffer: thread leria dados que outra ainda está escrevendo

\medskip
\textbf{Mitigação:} buffers separados por geração + Barrier com swap atômico
\end{alertblock}
\end{column}
\end{columns}

## Alternativas Descartadas

\begin{tabular}{p{3.5cm}p{6.5cm}}
\textbf{Alternativa} & \textbf{Por que descartada} \\
\hline
\texttt{scipy.ndimage.convolve} & Dependência extra sem ganho; NumPy manual é igualmente vetorizado \\
\hline
\texttt{shared\_memory} & Reduz IPC mas aumenta complexidade de gerenciamento; não muda conclusão do experimento \\
\hline
MPI (\texttt{mpi4py}) & Adequado para multi-nó; sem cluster disponível para demonstrar benefício \\
\hline
GPU / CUDA & Candidato ideal: embarassingly parallel; descartado por ausência de GPU no WSL2 \\
\hline
Blocos 2D & Reduz perímetro de borda, mas aumenta complexidade; desnecessário para $\leq 8$ workers \\
\end{tabular}

# Conclusão

## Conclusão

\textbf{O que foi implementado e demonstrado:}

\begin{enumerate}
  \item \textbf{Paralelismo não garante desempenho} — NumPy sequencial já usa SIMD; o overhead de coordenação domina para grids pequenos
  \item \textbf{O GIL é real, mas contornável} — threads com NumPy dão 1.51× em grids grandes porque o GIL é liberado durante operações C
  \item \textbf{IPC domina o custo de processos} — 4 MB/geração de serialização supera o ganho de paralelismo real
  \item \textbf{Lei de Amdahl empiricamente verificada} — fração serial de 22\% limita o speedup máximo independente de quantos workers
\end{enumerate}

\medskip
\begin{block}{Possibilidades de evolução}
GPU (CUDA/CuPy) $\rightarrow$ shared\_memory $\rightarrow$ MPI multi-nó $\rightarrow$ ghost rows assíncronas
\end{block}

## Obrigada!

\begin{center}
\Large \textbf{Game of Life Paralelo}

\medskip
\normalsize Particionamento Espacial, Sincronização de Bordas\\e Análise de Speedup em Python

\vspace{1cm}

\begin{columns}
\begin{column}{0.45\textwidth}
\begin{block}{Código}
\small \texttt{/ProgParalelaDistribuida/}\\
\texttt{source venv/bin/activate}\\
\texttt{python main.py benchmark}\\
\texttt{python main.py visualize}
\end{block}
\end{column}
\begin{column}{0.45\textwidth}
\begin{block}{Módulos}
\small \texttt{grid.py}\\
\texttt{sequential.py}\\
\texttt{parallel\_threads.py}\\
\texttt{parallel\_processes.py}
\end{block}
\end{column}
\end{columns}

\vspace{0.8cm}
\textit{Perguntas?}
\end{center}
