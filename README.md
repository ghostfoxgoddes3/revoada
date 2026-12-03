# Revoada — Correção de Simulado ENEM com TRI

Scripts em Python para corrigir simulados no formato ENEM e estimar a nota de cada
aluno por **Teoria de Resposta ao Item (TRI)**, usando o modelo logístico de
3 parâmetros (3PL), o mesmo em que se baseia a nota oficial do ENEM.

A nota **não** é soma de acertos nem soma de pesos: estima-se a proficiência
(`theta`) que melhor explica o *padrão* de respostas do aluno e converte-se esse
valor para a escala 0–1000 interpolando a curva real de acertos → nota mediana dos
Microdados do ENEM.

## Estrutura

```
revoada/
├── dia1/
│   ├── corrigir_tri_dia1.py     # correção do Dia 1 (LC 1–45, CH 46–90)
│   ├── gabarito_oficial.txt     # gabarito + classificação de dificuldade
│   ├── Simulado_ENEM_Dia1.pdf   # prova do Dia 1
│   └── gabaritos_txt/
│       └── Exemplo.txt          # formato de entrada (respostas fictícias)
├── dia2/
│   ├── corrigir_tri_dia2.py     # correção do Dia 2 (CN 91–135, MT 136–180)
│   ├── gabarito_oficial.txt
│   ├── Simulado_ENEM_Dia2.pdf   # prova do Dia 2
│   └── gabaritos_txt/
│       └── Exemplo.txt
├── .gitignore
├── LICENSE
└── README.md
```

> **Privacidade:** os cartões-resposta reais dos alunos, redações (PDF) e imagens
> ficam de fora do versionamento (ver `.gitignore`). O repositório traz apenas os
> scripts, os gabaritos oficiais e um exemplo de entrada anonimizado.

## Como usar

Requer apenas Python 3 (biblioteca padrão, sem dependências externas).

1. Coloque um arquivo `.txt` por aluno em `diaN/gabaritos_txt/`, no formato do
   `Exemplo.txt`:

   ```
   Aluno: Nome do Aluno
   Simulado ENEM - Dia 1 (questões 1 a 90)

   1) B
   2) B
   ...
   90) A
   ```

   - Marcação dupla é aceita (`12) C/D`) e conta como correta se qualquer
     alternativa bater com o gabarito.
   - No Dia 2 o cabeçalho pode incluir uma linha `Data:`, que é preservada.

2. Confira o gabarito em `diaN/gabarito_oficial.txt` (ou crie um `gabarito.txt`
   na mesma pasta, que tem prioridade).

3. Rode:

   ```bash
   python3 dia1/corrigir_tri_dia1.py
   python3 dia2/corrigir_tri_dia2.py
   ```

   Cada script:
   - imprime um relatório com acertos e notas por área;
   - **reescreve** cada `.txt` de aluno acrescentando o bloco de correção
     (acertos por área, nota TRI, `theta` e acertos efetivos). A reescrita é
     idempotente: rodar de novo não duplica o bloco.

## Como o TRI funciona aqui

Modelo 3PL, probabilidade de acerto do item *i* para um aluno de proficiência `theta`:

```
P_i(theta) = c + (1 - c) / (1 + exp(-D * a_i * (theta - b_i)))
D = 1.7   (constante de escalonamento usada pelo INEP)
```

- `a_i` — **discriminação**: o quanto o item separa quem sabe de quem não sabe.
- `b_i` — **dificuldade**: o `theta` em que a chance de acerto fica no meio.
- `c`  — **acerto casual** (chute): assíntota inferior, `0.2` para 5 alternativas.

Consequências (desejadas):

- questões **fáceis e discriminativas ancoram a nota** — acertá-las vale muito,
  errá-las derruba o `theta`;
- questões **muito difíceis** que quase ninguém acerta recebem `b` alto; acertá-las
  isoladamente parece chute (o termo `c` domina) e quase não movem o `theta` —
  na prática "quase se anulam".

### Calibração dos parâmetros

Os parâmetros **não** são calibrados como no INEP (que usa milhões de respostas).
Com uma turma pequena, eles são fixados assim:

- **`b` (dificuldade)** — derivado de "quantos acertam a questão".
  - **Dia 1:** o rótulo *Fácil/Média/Difícil* do gabarito é tratado como dado de
    amostra grande (taxas de acerto esperadas: F = 0,70 · M = 0,45 · D = 0,22) e
    combinado por média ponderada com a taxa de acerto da turma, dando mais peso
    ao rótulo (0,7 rótulo / 0,3 turma). Depois `b = -logit(p_combinado)`.
  - **Dia 2:** sem rótulos no gabarito, `b = -logit(p_turma)`. Se houver rótulos,
    basta preencher `MEDIAS`, `DIFICEIS` e `P_NIVEL` para combiná-los como no Dia 1.
- **`a` (discriminação)** — ponto-bisserial do item dentro da área (correlação
  entre acertar o item e o escore no restante da área), limitado à faixa `[0.3, 2.0]`.
- **`c`** — fixo em `0.2`.

O `theta` de cada aluno é estimado por **máxima verossimilhança** (busca 1D em
`[-4, 4]`) sobre o padrão de respostas da área.

### Conversão theta → nota (escala 0–1000)

A conversão **não é linear**. O `theta` posiciona o aluno (captando a coerência:
*quais* itens acertou, não só *quantos*); converte-se então para "acertos efetivos"
pela **curva característica do teste** (TCC = soma das `P_i(theta)`), e esse valor é
**interpolado** na curva real **acertos → nota mediana** observada nos Microdados do
ENEM, embutida nos scripts por área (`CURVA_REF`).

Assim, o topo e a saturação da escala vêm dos próprios dados oficiais, não de uma
reta entre extremos.

## Fonte das curvas de referência

Curvas acertos → nota mediana por área a partir dos Microdados do ENEM (INEP).
Referência de medianas por número de acertos consultada em
[alvoenem.com/quantos-acertos-enem](https://alvoenem.com/quantos-acertos-enem).
*Conteúdo rephrasado/resumido para conformidade com restrições de licenciamento.*

## Observações e limitações

- Projetado para turmas pequenas; os parâmetros são estimativas, não calibração
  oficial. As notas são **aproximações** para uso didático.
- Sem dependências externas — só a biblioteca padrão do Python 3.

## Licença

MIT — ver [LICENSE](LICENSE).
