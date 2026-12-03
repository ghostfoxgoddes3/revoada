#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Correção do Simulado ENEM - Dia 2 com nota por Teoria de Resposta ao Item (TRI, modelo 3PL).

Mesma metodologia do Dia 1 (ver dia1_26/corrigir_tri_dia1.py e o README para a explicação
completa do TRI). Resumo:

    P_i(theta) = c + (1 - c) / (1 + exp(-D * a_i * (theta - b_i))),  D = 1.7
    a_i : discriminação  = ponto-bisserial do item dentro da área
    b_i : dificuldade    = -logit(taxa de acerto); ver nota sobre dificuldade abaixo
    c   : acerto casual  = 0.2 (5 alternativas)

A nota de cada aluno:
  1. estima-se o theta por máxima verossimilhança sobre o PADRÃO de respostas da área
     (capta coerência: quais itens acertou, não só quantos);
  2. converte-se theta em "acertos efetivos" pela curva característica do teste
     (TCC = soma das P_i(theta));
  3. interpola-se esse valor na curva real ACERTOS->NOTA MEDIANA dos Microdados ENEM 2025.

DIFERENÇAS DO DIA 2:
  * Questões 91 a 180:  CN (Ciências da Natureza) 91-135  |  MT (Matemática) 136-180.
  * O gabarito.txt do Dia 2 NÃO traz classificação Fácil/Média/Difícil. Portanto a
    dificuldade (b) vem SOMENTE da taxa de acerto da turma: b = -logit(p_turma).
    Se um dia houver rótulos, preencha MEDIAS/DIFICEIS e P_NIVEL para combiná-los (como no Dia 1).
  * Os arquivos dos alunos têm cabeçalho com "Aluno:" e "Data:" que são preservados.

Curvas ACERTOS->NOTA MEDIANA (Microdados ENEM 2025 - INEP):
  https://alvoenem.com/quantos-acertos-enem  (3.455.194 participantes válidos)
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

# Curva de referência ACERTOS -> NOTA MEDIANA (Microdados ENEM 2025 - INEP), por área.
CURVA_REF = {
    'CN': [(0, 300.0), (10, 436.0), (15, 519.0), (20, 583.0), (25, 634.0),
           (30, 680.0), (35, 728.0), (40, 786.0), (45, 859.0)],
    'MT': [(0, 300.0), (10, 440.0), (15, 561.0), (20, 649.0), (25, 711.0),
           (30, 768.0), (35, 830.0), (40, 945.0), (45, 980.0)],
}

# Faixa de questões por área (Dia 2: CN 91-135, MT 136-180)
AREAS = {'CN': range(91, 136), 'MT': range(136, 181)}

Q_INI, Q_FIM = 91, 180

# Classificação de dificuldade: vazia no Dia 2 (sem rótulos no gabarito).
# Se preenchidos, P_NIVEL/PESO_* passam a combinar rótulo + turma como no Dia 1.
MEDIAS  = set()
DIFICEIS = set()
P_NIVEL = {'F': 0.70, 'M': 0.45, 'D': 0.22}
PESO_ROTULO = 0.7
PESO_TURMA  = 0.3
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
            m = re.match(r'\s*(\d+)\)\s*([A-Ea-e])', line)
            if m: gab[int(m.group(1))] = m.group(2).upper()
    esperado = Q_FIM - Q_INI + 1
    assert len(gab) == esperado, f"gabarito com {len(gab)} itens (esperado {esperado})"
    return gab

def parse_aluno(path):
    """Preserva cabeçalho (Aluno/Data/título) e lê respostas; ignora bloco de correção anterior."""
    header = []; ans = {}; nome = None
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.startswith("--- Correção"):
                break
            m = re.match(r'\s*(\d+)\)\s*(.*)', line)
            if m:
                q = int(m.group(1))
                if Q_INI <= q <= Q_FIM:
                    ans[q] = re.findall(r'[A-E]', m.group(2).upper())
                    continue
            if not ans:
                header.append(line.rstrip("\n"))
                mn = re.match(r'Aluno:\s*(.+)', line)
                if mn: nome = mn.group(1).strip()
    while header and header[-1].strip() == "":
        header.pop()
    return nome, header, ans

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
    qs_all = list(range(Q_INI, Q_FIM + 1))

    acertou = lambda ans, q: 1 if gab[q] in ans.get(q, []) else 0
    X = {p: {q: acertou(ans, q) for q in qs_all} for p, (nome, hdr, ans) in alunos.items()}

    # dificuldade
    p_turma = {q: sum(X[p][q] for p in alunos) / N for q in qs_all}
    b_item = {}
    for q in qs_all:
        if MEDIAS or DIFICEIS:
            p_comb = PESO_ROTULO * P_NIVEL[nivel(q)] + PESO_TURMA * p_turma[q]
            b_item[q] = -logit(p_comb)
        else:
            b_item[q] = -logit(p_turma[q])

    # discriminação (ponto-bisserial dentro da área)
    def ponto_bisserial(q):
        a = area(q); qsub = [x for x in AREAS[a] if x != q]
        xs = [X[p][q] for p in alunos]
        ys = [sum(X[p][x] for x in qsub) for p in alunos]
        n = len(xs); mx = sum(xs)/n; my = sum(ys)/n
        num = sum((xs[i]-mx)*(ys[i]-my) for i in range(n))
        dx = math.sqrt(sum((v-mx)**2 for v in xs)); dy = math.sqrt(sum((v-my)**2 for v in ys))
        return 0.0 if dx == 0 or dy == 0 else num/(dx*dy)
    a_item = {q: max(0.3, min(2.0, 0.8 + 1.2 * ponto_bisserial(q))) for q in qs_all}

    # conversão theta -> nota via curva real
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
        return round(interp_curva(acertos_esperados(theta, a), a), 1)

    resultados = []
    for p, (nome, header, ans) in sorted(alunos.items()):
        resp = X[p]
        ac = {a: sum(resp[q] for q in AREAS[a]) for a in AREAS}
        th = {a: estima_theta(list(AREAS[a]), resp, a_item, b_item) for a in AREAS}
        ac_esp = {a: acertos_esperados(th[a], a) for a in AREAS}
        nota = {a: nota_area(th[a], a) for a in AREAS}
        dup = [q for q in qs_all if len(ans.get(q, [])) > 1]

        linhas = list(header) + [""]
        for q in qs_all:
            linhas.append(f"{q}) {'/'.join(ans.get(q, []))}")
        linhas += ["", "--- Correção (gabarito oficial Dia 2) ---",
                   f"CN: {ac['CN']}/45 (questões 91 a 135)",
                   f"MT: {ac['MT']}/45 (questões 136 a 180)",
                   f"Total: {ac['CN']+ac['MT']}/90", "",
                   "Nota TRI (3PL; interpolada na curva real acertos->nota, Microdados ENEM 2025 INEP):",
                   f"  CN: {nota['CN']}   (theta={th['CN']:.2f} | acertos efetivos TRI={ac_esp['CN']:.1f}/45)",
                   f"  MT: {nota['MT']}   (theta={th['MT']:.2f} | acertos efetivos TRI={ac_esp['MT']:.1f}/45)"]
        if dup:
            itens = "; ".join(f"{q} -> {'/'.join(ans[q])}" for q in dup)
            linhas += ["",
                       "Observação: questões com marcação dupla no cartão, consideradas CERTAS",
                       "se qualquer alternativa bate com o gabarito:",
                       f"  {itens}"]
        with open(p, "w", encoding="utf-8") as f:
            f.write("\n".join(linhas) + "\n")
        resultados.append((os.path.basename(p), ac, nota, th, ac_esp, dup))

    # gabarito_oficial.txt (sem eventuais marcas, letras em maiúsculo)
    with open(os.path.join(BASE, "gabarito_oficial.txt"), "w", encoding="utf-8") as f:
        f.write("Gabarito oficial\nSimulado ENEM - Dia 2 (questões 91 a 180)\n\n")
        for q in qs_all:
            f.write(f"{q}) {gab[q]}\n")

    print(f"{'Arquivo':16} {'CN':>6} {'MT':>6} {'notaCN':>8} {'notaMT':>8}")
    for fn, ac, nota, th, ac_esp, dup in resultados:
        print(f"{fn:16} {ac['CN']:>4}/45 {ac['MT']:>4}/45 {nota['CN']:>8} {nota['MT']:>8}"
              + (f"  duplas={dup}" if dup else ""))


if __name__ == "__main__":
    main()
