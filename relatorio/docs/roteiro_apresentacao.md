# Roteiro de Apresentação — Game of Life Paralelo
**Computação Paralela e Sistemas Distribuídos — 2026.1**
**Tempo estimado: 12–15 minutos**

---

> **Como usar este roteiro:**
> Texto normal = o que falar.
> *Itálico* = ação ou movimento.
> Não precisa decorar palavra por palavra — leia os pontos e fale com suas palavras.
> Antes de apresentar: pressione **F** para tela cheia, **S** para abrir o modo apresentador (suas notas aparecem em outra janela).

---

## Slide 1 — Título

*Aguarde todos se acomodarem. Respire fundo. Olhe para a plateia.*

"Boa tarde. Meu trabalho é sobre o Jogo da Vida de Conway implementado de três formas diferentes — sequencial, com threads e com processos — e a análise de qual delas performa melhor e por quê."

*Avance.*

---

## Slide 2 — Jogo da Vida de Conway

*Aponte para as quatro regras na tela.*

"O Jogo da Vida é um autômato celular. Você tem um grid de células, cada uma podendo estar viva ou morta. A cada geração, quatro regras simples definem o que acontece com cada célula — baseado apenas na quantidade de vizinhos vivos ao redor dela."

"O que torna isso computacionalmente interessante é o custo: O de N ao quadrado por geração. Para um grid de 2000 por 2000, são 4 milhões de células. Em 100 gerações, 400 milhões de operações. Isso justifica investigar paralelismo."

*Avance.*

---

## Slide 3 — Requisitos Técnicos da Solução

*Percorra a tabela lentamente, linha por linha.*

"Antes de propor qualquer solução, identifiquei os requisitos técnicos do problema. Precisamos de desempenho, mas também precisamos garantir concorrência correta — vários workers operando ao mesmo tempo. Precisamos de consistência — nenhum worker pode ler dados que outro ainda está escrevendo. Precisamos de sincronização ao final de cada geração. E precisamos medir escalabilidade — o ganho real ao adicionar workers."

"Esses requisitos guiaram todas as decisões de implementação."

*Avance.*

---

## Slide 4 — Independência de Dados

"A propriedade fundamental que torna o paralelismo possível aqui é a independência de dados: o estado de uma célula na geração T+1 depende apenas dos seus vizinhos na geração T. Isso significa que, dado o estado atual, todas as células podem ser calculadas ao mesmo tempo."

*Aponte para o diagrama de particionamento.*

"A estratégia adotada é a decomposição por domínio — dividir o grid em faixas horizontais e entregar uma faixa para cada worker. A única complicação são as bordas entre faixas adjacentes, que resolvemos com ghost rows."

*Avance.*

---

## Slide 5 — Ghost Rows

*Aponte para o diagrama.*

"O problema das bordas é este: para calcular a primeira linha da Faixa 1, o worker precisa saber o estado da última linha da Faixa 0 — que é responsabilidade de outro worker."

"A solução são as ghost rows — linhas fantasma. Antes de cada geração, copiamos a última linha da faixa de cima e a primeira linha da faixa de baixo e entregamos junto com a faixa real de cada worker. Com isso, cada worker tem tudo que precisa para calcular sua faixa de forma completamente independente."

"Nas extremidades do grid, usamos condições toroidais — a borda de cima usa a última linha do grid inteiro, como se ele dobrasse em si mesmo."

*Avance.*

---

## Slide 6 — Arquitetura — Três Versões

*Aponte para a tabela de módulos à esquerda.*

"O projeto tem sete módulos. O mais importante é o grid.py, que contém as primitivas compartilhadas pelas três versões — incluindo a contagem de vizinhos."

*Aponte para o código à direita.*

"A contagem de vizinhos usa NumPy vetorizado: em vez de iterar célula por célula com Python puro, deslocamos o array inteiro em cada uma das oito direções e somamos. Isso é executado em C, com SIMD — sem nenhum loop Python."

"E um ponto importante: as três versões produzem resultado idêntico para qualquer grid. Corretude verificada."

*Avance.*

---

## Slide 7 — Versão com Threads

"A versão com threads usa memória compartilhada — todas as threads enxergam o mesmo grid. Isso é eficiente, mas cria um risco: se uma thread lê um dado que outra ainda está escrevendo, o resultado é incorreto — e silencioso, sem erro, sem crash. Isso é uma race condition."

*Aponte para a explicação do double-buffer.*

"A solução é o double-buffering. As threads sempre leem do Buffer A, que é imutável durante toda a geração. Sempre escrevem no Buffer B, cada uma na sua faixa exclusiva — sem sobreposição. Ao final da geração, fazemos um swap atômico entre A e B usando o threading.Barrier com o parâmetro action."

*Aponte para o diagrama de timeline.*

"O Barrier garante que nenhuma thread começa a próxima geração antes de todas terminarem a atual. O swap acontece exatamente uma vez, no momento em que a última thread chega na barreira. Isso garante consistência total."

*Avance.*

---

## Slide 8 — Versão com Processos

"A versão com processos é fundamentalmente diferente. Processos têm memória isolada — não há risco de race condition, mas também não há compartilhamento. Cada dado precisa ser transferido explicitamente."

*Percorra os quatro passos.*

"O fluxo por geração é: o processo principal constrói as ghost rows para cada worker, serializa com tobytes, envia pelo Pool.map via pipe interno do Python, os workers computam em paralelo, e os resultados voltam serializados."

*Aponte para a caixa da fórmula de volume.*

"Para um grid 2000 por 2000 com 4 workers, isso é aproximadamente 4 megabytes de dados indo e voltando por geração. Em 50 gerações, 200 megabytes de IPC. Esse custo é o que vai dominar os resultados."

*Avance.*

---

## Slide 9 — O GIL do Python

"Para entender os resultados, preciso explicar o GIL — Global Interpreter Lock. É um mutex interno do CPython que impede que duas threads executem bytecode Python ao mesmo tempo. Em código Python puro, threads não paralelizam."

*Aponte para o lado direito.*

"Mas o NumPy libera o GIL durante operações nativas em C. Então quando chamamos np.pad ou o slicing vetorizado, o GIL é liberado e as threads podem se sobrepor em núcleos diferentes."

"Processos não têm esse problema — cada processo tem seu próprio interpretador Python, sem GIL compartilhado. Mas pagam o custo de IPC. Essa é a tensão central do experimento."

*Avance.*

---

## Slide 10 — Resultados: Grids 500 e 1000

*Aponte para as duas tabelas.*

"Nos grids 500 por 500 e 1000 por 1000, o resultado é claro: o sequencial sempre vence."

"Isso pode parecer frustrante, mas é exatamente o que a teoria prevê. O NumPy sequencial já usa SIMD — uma geração de 1000 por 1000 leva menos de um milissegundo. O overhead de barreira ou IPC é comparável a esse tempo. Não tem margem para o paralelismo compensar."

*Avance.*

---

## Slide 11 — Resultados: Grid 2000×2000

*Aponte para os valores em negrito.*

"Com o grid 2000 por 2000, finalmente o paralelismo aparece. Dois e quatro threads dão speedup positivo — 1.47 e 1.51 vezes mais rápido que o sequencial."

"Mas dois pontos chamam atenção. Primeiro: processos continuam abaixo do sequencial — o IPC domina mesmo com o grid grande. Segundo: 8 threads é pior que 4, com speedup de 0.81 — ou seja, mais lento que o sequencial."

*Avance.*

---

## Slide 12 — Por que Esses Resultados?

*Leia cada bloco pausadamente, sem pressa.*

"Sequencial competitivo: NumPy com SIMD é muito eficiente. O overhead de qualquer coordenação paralela compete com menos de 1ms de computação."

"Threads melhores que processos: threads leem ghost rows diretamente da memória compartilhada, sem cópia. Processos serializam 4 megabytes por geração."

"8 threads pior que 4: dois motivos — o overhead do Barrier cresce com mais threads, e há contenção de cache L3. Com 8 threads operando em faixas simultâneas, os dados de uma faixa expulsam os dados de outra do cache do processador, tornando os acessos à memória mais lentos."

"Processos nunca vencem: mesmo com grids maiores, onde a computação cresce mais que o IPC, a proporção nunca é suficiente para compensar."

*Avance.*

---

## Slide 13 — Lei de Amdahl — Fórmula

*Aponte para a fórmula.*

"A Lei de Amdahl diz que o speedup máximo de qualquer programa paralelo é limitado pela fração serial — a parte que não pode ser paralelizada."

"Usei os resultados empíricos para calcular essa fração. Com speedup observado de 1.51 vezes com 4 threads, resolvo a equação e obtenho f igual a aproximadamente 0.22 — ou seja, 22% do tempo é serial."

*Aponte para a lista da esquerda.*

"Esses 22% são compostos pela construção das ghost rows, pelo merge dos resultados e pelo overhead do Barrier."

*Avance.*

---

## Slide 14 — Lei de Amdahl — Tabela de Speedup

*Percorra a tabela comparando teórico e observado.*

"Com 22% serial, o speedup máximo teórico com N workers segue esses valores. Mas o speedup observado é sempre menor que o teórico — porque a Lei de Amdahl não modela contenção de cache nem overhead de troca de contexto."

"E o mais importante: independente de quantos workers adicionemos, esse programa nunca passaria de 4.5 vezes mais rápido. Esse é o limite imposto pela fração serial."

*Avance.*

---

## Slide 15 — Gargalos e Riscos

*Percorra a tabela de gargalos rapidamente.*

"Identifiquei cinco gargalos. O IPC de processos é de alto impacto — é o principal responsável pelo desempenho ruim dos processos. O overhead do Barrier e a contenção de cache são médios — explicam por que 8 threads perde para 4."

*Aponte para o bloco de risco.*

"O risco principal era a race condition — sem double-buffer, uma thread poderia ler dados que outra ainda está escrevendo, gerando resultado incorreto silencioso. A mitigação com buffers separados e swap atômico elimina esse risco completamente."

*Avance.*

---

## Slide 16 — Alternativas Descartadas

*Percorra a tabela com calma.*

"Avaliei e descartei seis alternativas. scipy.ndimage faz a mesma coisa que o NumPy manual, com dependência extra. shared_memory reduziria o IPC mas tornaria o gerenciamento muito mais complexo — e não mudaria a conclusão do experimento. MPI é adequado para clusters multi-nó, que não temos disponível. GPU seria a maior evolução — o problema é embarrassingly parallel e o speedup esperado é de 10 a 100 vezes — mas sem GPU no WSL2. Blocos 2D reduzem o perímetro de borda mas aumentam a complexidade sem necessidade para até 8 workers."

*Avance.*

---

## Slide 17 — Conceitos da Disciplina Aplicados

*Percorra a tabela linha por linha.*

"Para amarrar com a disciplina: threads — versão com threading, paralelismo com memória compartilhada. Processos — versão com Pool.map, paralelismo isolado. Concorrência — múltiplos workers simultâneos. Sincronização — Barrier coordenando workers. Consistência — double-buffering garantindo leitura sempre de dados completos. Comunicação — IPC entre processos via pipe. Paralelismo — decomposição do domínio em faixas. E observabilidade — benchmark com time.perf_counter e gráfico de speedup."

*Avance.*

---

## Slide 18 — Conclusão

*Leia cada ponto pausadamente.*

"Quatro conclusões principais."

"Primeiro: paralelismo não garante desempenho. NumPy sequencial já é muito eficiente. Para grids pequenos, o overhead de coordenação domina."

"Segundo: o GIL é real, mas contornável. Threads com NumPy deram 1.51 vezes de speedup porque o GIL é liberado durante operações em C."

"Terceiro: IPC domina o custo de processos. Quatro megabytes de serialização por geração superam o ganho do paralelismo real sem GIL."

"Quarto — e mais importante: a Lei de Amdahl foi verificada empiricamente. Calculei a fração serial de 22% a partir dos dados reais, e esse valor limita o speedup máximo a 4.5 vezes, independente de quantos workers."

*Pause um segundo.*

"Como evoluções futuras: GPU seria a maior mudança, com speedup esperado de 10 a 100 vezes. shared_memory eliminaria o IPC de processos. MPI escalaria para clusters. E ghost rows assíncronas reduziriam o overhead da barreira."

*Avance.*

---

## Slide 19 — Obrigada

*Sorria. Olhe para a plateia. Não olhe para o slide.*

"É isso. Obrigada. Fico à disposição para perguntas."

*Aguarde. Não fale mais nada. Deixe o silêncio convidar as perguntas.*

---

## Perguntas Prováveis na Arguição

**"Por que não usou GPU?"**
"GPU seria a melhor solução para esse problema — é embarrassingly parallel. O motivo é o ambiente: WSL2 não tem acesso direto à GPU com CUDA. Seria a próxima evolução natural."

**"Por que processos são mais lentos que threads se não têm GIL?"**
"O paralelismo real dos processos existe, mas o custo de IPC — serializar e deserializar 4 megabytes por geração — supera o ganho. Threads pagam muito menos por compartilhar memória diretamente."

**"O que é race condition e como você evitou?"**
"Race condition ocorre quando duas threads acessam o mesmo dado simultaneamente e pelo menos uma escreve. Evitei com double-buffering: leitura sempre do Buffer A, imutável durante a geração; escrita no Buffer B, com faixas exclusivas por thread. Swap atômico via Barrier."

**"O que é o Barrier?"**
"É uma primitiva de sincronização que faz todas as threads esperarem até que todas cheguem a um ponto. Quando a última chega, executa a função action — no nosso caso, o swap dos buffers. Isso garante que nenhuma thread leia uma geração parcial."

**"Por que 8 threads é pior que 4?"**
"Dois motivos: o overhead do Barrier cresce com mais threads, e há contenção de cache L3 — com 8 faixas sendo processadas simultaneamente, os dados de uma expulsam os de outra do cache, tornando os acessos à memória mais lentos."

**"O que é a Lei de Amdahl?"**
"É um modelo teórico que diz que o speedup máximo de um programa paralelo é limitado pela fração serial — a parte que não pode ser paralelizada. Com 22% serial, o limite teórico é 4.5 vezes, independente do número de workers. Calculei esse valor a partir dos dados reais do benchmark."

**"O que são ghost rows?"**
"São cópias das linhas de borda das faixas adjacentes. Cada worker precisa das linhas vizinhas para calcular as bordas da sua faixa. Em vez de comunicação durante o cálculo, pré-computamos essas cópias antes de cada geração e entregamos junto com a faixa — mantendo os workers completamente independentes durante o cálculo."

**"Quais foram os principais trade-offs do projeto?"**
"Tive vários. O mais central foi threads versus processos: threads têm o GIL mas compartilham memória, processos têm paralelismo real mas pagam IPC. Os dados mostraram que o IPC custa mais do que o GIL perde — por isso threads venceram."

"No design de sincronização, escolhi double-buffering em vez de locks. Locks criam contenção quando várias threads esperam a mesma região. Double-buffering elimina isso completamente — o custo é usar o dobro de memória, dois grids em vez de um."

"No particionamento, escolhi faixas horizontais em vez de blocos 2D. Blocos 2D reduzem o perímetro de borda — menos dados de ghost — mas cada worker teria quatro vizinhos em vez de dois, muito mais complexo. Para até 8 workers, faixas são suficientes."

"No IPC de processos, a primeira versão enviava o grid inteiro para cada worker. Otimizei para enviar só a faixa mais ghost rows — o volume total ficou constante independente do número de workers."

"E o Pool de processos: criei uma vez e reutilizei em todas as gerações. Criar e destruir o Pool a cada geração teria custo de fork a cada iteração — completamente inviável."

**"Por que double-buffering e não um lock por célula?"**
"Lock por célula seria mais granular, mas o custo de aquisição de lock multiplicado por 4 milhões de células por geração seria catastrófico. Double-buffering tem custo zero de sincronização durante o cálculo — toda a coordenação acontece uma única vez, no Barrier, ao final da geração."

**"Você mediria de forma diferente?"**
"Sim. Adicionaria profiling por fase — separar o tempo de ghost rows, o tempo de cálculo e o tempo de Barrier individualmente. Isso tornaria mais precisa a estimativa da fração serial e confirmaria empiricamente de onde vem cada overhead."

---

## Trade-offs — Tabela de Referência Rápida

Use se o professor pedir uma visão geral.

| Decisão | Alternativa | Ganhou | Perdeu |
|---|---|---|---|
| Threads | Processos | Zero IPC | GIL parcial |
| Processos | Threads | Sem GIL | 4 MB IPC/geração |
| Double-buffering | Locks por linha | Zero contenção | Dobro de memória |
| Faixas horizontais | Blocos 2D | Simplicidade | Mais borda relativa |
| Ghost rows pré-computadas | Comunicação assíncrona | Corretude simples | Tempo serial extra |
| IPC só da faixa | IPC do grid inteiro | Menos dados | Código mais complexo |
| Pool reutilizado | Pool por geração | Sem custo de fork | Gerenciar ciclo de vida |

---

## Dicas Finais

- Fale devagar. Você conhece o assunto melhor do que parece.
- Quando não souber uma resposta: "Não testei esse caso, mas minha hipótese é..." — isso é melhor que silêncio.
- Se travar no slide: olhe para a tabela e leia uma linha de cada vez. Isso sempre funciona.
- Nunca diga "é só isso" ou "acho que é isso" — transmite insegurança.
- Diga "Boa pergunta" e tome dois segundos antes de responder — parece confiança, não hesitação.
