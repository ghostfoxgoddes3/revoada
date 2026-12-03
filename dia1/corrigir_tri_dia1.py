#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Correção do Simulado ENEM - Dia 1 com nota por Teoria de Resposta ao Item (TRI, modelo 3PL).

================================ COMO O TRI FUNCIONA ================================
A nota NÃO é soma de acertos nem soma de pesos. Estima-se a proficiência (theta) que
melhor explica o PADRÃO de respostas do aluno, pelo modelo logístico de 3 parâmetros:

    P_i(theta) = c + (1 - c) / (1 + exp(-D * a_i * (theta - b_i)))
    D = 1.7  (constante de escalonamento usada pelo INEP)

    a_i : discriminação  -> quanto o item separa quem sabe de quem não sabe
    b_i : dificuldade    -> ponto de theta em que a chance de acerto fica no meio
    c   : acerto casual  -> assíntota inferior (chute); 0.2 p/ 5 alternativas

Consequências corretas (e que o usuário pediu):
  * questões FÁCEIS e discriminativas ANCORAM a nota: acertá-las vale muito,
    errá-las derruba bastante o theta;
  * questões MUITO DIFÍCEIS que quase ninguém acerta recebem b muito alto; acertá-las
    isoladamente (sem acertar as fáceis) parece CHUTE -> o termo c domina e o theta
    quase não se move -> elas "quase se anulam".

Parâmetros a, b, c NÃO são calibrados como no INEP (que usa milhões de respostas).
Com uma turma pequena, eles são FIXADOS a partir de:
  - b : derivado de "quantos acertam a questão". O rótulo Fácil/Média/Difícil do gabarito
        é tratado como DADO DE AMOSTRA GRANDE (taxa de acerto esperada na população:
        F=0,70  M=0,45  D=0,22) e combinado com a taxa de acerto da turma (11 alunos),
        dando mais peso ao rótulo. Depois b = -logit(p_combinado).
  - a : ponto-bisserial do item dentro da área (correlação item x escore)
  - c : 0.2
O theta de cada aluno é então estimado por máxima verossimilhança (MLE 1D).

ESCALA: a conversão theta -> nota NÃO é linear. O theta posiciona o aluno (captando a
coerência: quais itens acertou, não só quantos) e é convertido em "acertos efetivos"
pela curva característica do teste (TCC = soma das P_i(theta)); esse valor é então
INTERPOLADO na curva real ACERTOS->NOTA observada nos Microdados ENEM 2025 (INEP),
que traz a nota mediana para 10,15,20,25,30,35,40,45 acertos em cada área.
Assim, 31 acertos em LC caem em ~607, como nos dados oficiais, e o topo/saturação
da escala vem dos próprios dados, não de uma reta entre extremos.
====================================================================================
"""
import os, re, glob, math

# ===================== CONFIGURAÇÃO (ajustável) =====================
BASE = os.path.dirname(os.path.abspath(__file__))
TXT  = os.path.join(BASE, "gabaritos_txt")
# Fonte do gabarito: usa gabarito.txt se existir; senão cai para o gabarito_oficial.txt.
GABARITO = os.path.join(BASE, "gabarito.txt")
if not os.path.exists(GABARITO):
    GABARITO = os.path.join(BASE, "gabarito_oficial.txt")

D = 1.7
C_GUESS = 0.2

# Curva de referência ACERTOS -> NOTA MEDIANA (microdados oficiais ENEM 2025), por área.
# A conversão da proficiência (theta) para a escala 0-1000 NÃO é linear: segue a curva
# real observada no ENEM. Ancoramos nos pontos reais (10,15,20,25,30,35,40,45 acertos)
# e interpolamos a posição do aluno dada pelo theta (via acertos esperados da TCC).
# Fonte: Microdados ENEM 2025 - INEP (medianas de nota TRI por nº de acertos, por área).
#   https://alvoenem.com/quantos-acertos-enem  (3.455.194 participantes válidos)
# Validação: LC 30->601 e 35->635 => 31 acertos ~607,8, batendo com a referência
# informada (31 acertos em LC ~607, faixa 596-618).
# Cada lista é [(acertos, nota_mediana), ...] em ordem crescente.
CURVA_REF = {
    'LC': [(0, 300.0), (10, 427.0), (15, 492.0), (20, 535.0), (25, 569.0),
           (30, 601.0), (35, 635.0), (40, 684.0), (45, 795.0)],
    'CH': [(0, 300.0), (10, 428.0), (15, 506.0), (20, 562.0), (25, 603.0),
           (30, 642.0), (35, 686.0), (40, 746.0), (45, 830.0)],
}

# Faixa de questões por área (Dia 1: LC 1-45, CH 46-90)
AREAS = {'LC': range(1, 46), 'CH': range(46, 91)}

# Classificação de dificuldade (do gabarito.txt). "Fáceis" = as que sobram.
MEDIAS  = {4,6,9,11,15,19,20,21,25,26,27,28,30,36,37,38,40,42,
           46,47,48,50,52,57,59,62,63,64,65,66,67,68,69,71,75,83,86,89}
DIFICEIS = {23,24,29,34,51,56,70,77,82,85}

# O rótulo F/M/D é tratado como DADO DE AMOSTRA GRANDE sobre "quantos acertam a questão":
# cada nível tem uma taxa de acerto esperada (proporção da população que acerta).
# Essa taxa é combinada com a taxa empírica da turma (amostra pequena) por média
# ponderada de proporções, dando MAIS peso ao rótulo por vir de amostra maior/confiável.
# A dificuldade b do item sai de b = -logit(p_combinado).
P_NIVEL = {'F': 0.70, 'M': 0.45, 'D': 0.22}   # taxa de acerto esperada por nível
PESO_ROTULO = 0.7     # peso da amostra grande (rótulo)
PESO_TURMA  = 0.3     # peso da amostra pequena (11 alunos do simulado)
N_QUESTOES = 90
# ===================================================================


def nivel(q):
    if q in DIFICEIS: return 'D'
    if q in MEDIAS:   return 'M'
    return 'F'

def area(q):
    for a, rng in AREAS.items():
        if q in rng: return a
    raise ValueError(q)

def carrega_gabarito():
    gab = {}
    with open(GABARITO, encoding="utf-8") as f:
        for line in f:
            m = re.match(r'\s*(\d+)\)\s*([A-E])', line)
            if m: gab[int(m.group(1))] = m.group(2)
    assert len(gab) == N_QUESTOES, f"gabarito com {len(gab)} itens"
    return gab

def parse_aluno(path):
    """Lê nome e respostas; ignora bloco de correção anterior (idempotente)."""
    nome = None; ans = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("--- Correção"):
                break
            mn = re.match(r'Aluno:\s*(.+)', line)
            if mn: nome = mn.group(1).strip()
            m = re.match(r'\s*(\d+)\)\s*(.+)', line)
            if m:
                ans[int(m.group(1))] = re.findall(r'[A-E]', m.group(2).upper())
    return nome, ans

def logit(p):
    p = min(max(p, 1e-3), 1 - 1e-3)
    return math.log(p / (1 - p))

def P(theta, a, b, c=C_GUESS):
    return c + (1 - c) / (1 + math.exp(-D * a * (theta - b)))

def loglik(theta, itens, resp, a_item, b_item):
    s = 0.0
    for q in itens:
        p = min(max(P(theta, a_item[q], b_item[q]), 1e-9), 1 - 1e-9)
        s += math.log(p) if resp[q] == 1 else math.log(1 - p)
    return s

def estima_theta(itens, resp, a_item, b_item):
    best = None; bt = None; g = -4.0
    while g <= 4.0 + 1e-9:
        ll = loglik(g, itens, resp, a_item, b_item)
        if best is None or ll > best: best, bt = ll, g
        g += 0.01
    return bt


def main():
    gab = carrega_gabarito()
    arquivos = sorted(glob.glob(os.path.join(TXT, "*.txt")))
    alunos = {p: parse_aluno(p) for p in arquivos}
    N = len(alunos)

    acertou = lambda ans, q: 1 if gab[q] in ans.get(q, []) else 0
    X = {p: {q: acertou(ans, q) for q in range(1, N_QUESTOES + 1)}
         for p, (nome, ans) in alunos.items()}

    # taxa de acerto empírica (turma de 11) e taxa esperada pelo rótulo (amostra grande)
    p_turma = {q: sum(X[p][q] for p in alunos) / N for q in range(1, N_QUESTOES + 1)}

    # p combinado: média ponderada de proporções (rótulo pesa mais, por ser amostra grande)
    p_comb = {}
    for q in range(1, N_QUESTOES + 1):
        p_comb[q] = PESO_ROTULO * P_NIVEL[nivel(q)] + PESO_TURMA * p_turma[q]

    # b: dificuldade derivada de quantos acertam -> b = -logit(p_comb)
    b_item = {q: -logit(p_comb[q]) for q in range(1, N_QUESTOES + 1)}

    # a: ponto-bisserial dentro da área
    def ponto_bisserial(q):
        a = area(q); qs = [x for x in AREAS[a] if x != q]
        xs = [X[p][q] for p in alunos]
        ys = [sum(X[p][x] for x in qs) for p in alunos]
        n = len(xs); mx = sum(xs)/n; my = sum(ys)/n
        num = sum((xs[i]-mx)*(ys[i]-my) for i in range(n))
        dx = math.sqrt(sum((v-mx)**2 for v in xs)); dy = math.sqrt(sum((v-my)**2 for v in ys))
        return 0.0 if dx == 0 or dy == 0 else num/(dx*dy)
    a_item = {q: max(0.3, min(2.0, 0.8 + 1.2 * ponto_bisserial(q)))
              for q in range(1, N_QUESTOES + 1)}

    # --- conversão theta -> nota via curva real (TCC + interpolação dos microdados) ---
    # TCC: nº esperado de acertos na área para um dado theta = soma das P_i(theta).
    def acertos_esperados(theta, a):
        return sum(P(theta, a_item[q], b_item[q]) for q in AREAS[a])

    def interp_curva(acertos, a):
        pts = CURVA_REF[a]
        if acertos <= pts[0][0]:  return pts[0][1]
        if acertos >= pts[-1][0]: return pts[-1][1]
        for i in range(1, len(pts)):
            x0, y0 = pts[i-1]; x1, y1 = pts[i]
            if acertos <= x1:
                t = (acertos - x0) / (x1 - x0)
                return y0 + t * (y1 - y0)
        return pts[-1][1]

    def nota_area(theta, a):
        # posiciona o aluno pelo TRI (theta capta coerência) e converte pela curva real
        ac_esp = acertos_esperados(theta, a)
        return round(interp_curva(ac_esp, a), 1)

    resultados = []
    for p, (nome, ans) in sorted(alunos.items()):
        resp = X[p]
        ac = {a: sum(resp[q] for q in AREAS[a]) for a in AREAS}
        th = {a: estima_theta(list(AREAS[a]), resp, a_item, b_item) for a in AREAS}
        ac_esp = {a: acertos_esperados(th[a], a) for a in AREAS}
        nota = {a: nota_area(th[a], a) for a in AREAS}
        dup = [q for q in range(1, N_QUESTOES + 1) if len(ans.get(q, [])) > 1]

        linhas = [f"Aluno: {nome}", "Simulado ENEM - Dia 1 (questões 1 a 90)", ""]
        for q in range(1, N_QUESTOES + 1):
            linhas.append(f"{q}) {'/'.join(ans.get(q, []))}")
        linhas += ["", "--- Correção (gabarito oficial Dia 1) ---",
                   f"LC: {ac['LC']}/45 (questões 1 a 45)",
                   f"CH: {ac['CH']}/45 (questões 46 a 90)",
                   f"Total: {ac['LC']+ac['CH']}/90", "",
                   "Nota TRI (3PL; interpolada na curva real acertos->nota, Microdados ENEM 2025 INEP):",
                   f"  LC: {nota['LC']}   (theta={th['LC']:.2f} | acertos efetivos TRI={ac_esp['LC']:.1f}/45)",
                   f"  CH: {nota['CH']}   (theta={th['CH']:.2f} | acertos efetivos TRI={ac_esp['CH']:.1f}/45)"]
        if dup:
            itens = "; ".join(f"{q} -> {'/'.join(ans[q])}" for q in dup)
            linhas += ["",
                       "Observação: questões com marcação dupla no cartão, consideradas CERTAS",
                       "se qualquer alternativa bate com o gabarito:",
                       f"  {itens}"]
        with open(p, "w", encoding="utf-8") as f:
            f.write("\n".join(linhas) + "\n")
        resultados.append((os.path.basename(p), ac, nota, th, dup))

    # gabarito_oficial.txt
    with open(os.path.join(BASE, "gabarito_oficial.txt"), "w", encoding="utf-8") as f:
        f.write("Gabarito oficial\nSimulado ENEM - Dia 1 (questões 1 a 90)\n\n")
        for q in range(1, N_QUESTOES + 1):
            f.write(f"{q}) {gab[q]}\n")
        f.write("\n--- Classificação de dificuldade ---\n")
        f.write("Fáceis: " + ", ".join(str(q) for q in range(1, N_QUESTOES+1) if nivel(q)=='F') + "\n")
        f.write("Médias: " + ", ".join(map(str, sorted(MEDIAS))) + "\n")
        f.write("Difíceis: " + ", ".join(map(str, sorted(DIFICEIS))) + "\n")

    # relatório
    print(f"{'Arquivo':16} {'LC':>6} {'CH':>6} {'notaLC':>8} {'notaCH':>8}")
    for fn, ac, nota, th, dup in resultados:
        print(f"{fn:16} {ac['LC']:>4}/45 {ac['CH']:>4}/45 {nota['LC']:>8} {nota['CH']:>8}"
              + (f"  duplas={dup}" if dup else ""))


if __name__ == "__main__":
    main()
