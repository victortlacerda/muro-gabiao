"""Desenhos, avisos e relatório da comparação de muros."""
from __future__ import annotations

import html
import math
import time

from .. import calculo as K
from .. import desenho as D
from .. import memoria as M
from ..desenho import br
from . import busca

NOMES = {"economica": "Econômica", "equilibrada": "Equilibrada", "conservadora": "Conservadora"}
CORES = {"economica": "#b45309", "equilibrada": "#1d4ed8", "conservadora": "#047857"}
CRITERIOS = {
    "folga": "Folga: quanto cada verificação passa do exigido (valor / exigido − 1). A folga do muro é a da verificação mais apertada.",
    "economica": "A de menor consumo entre as que atendem a tudo. Costuma ter a menor folga.",
    "equilibrada": "O ponto em que gastar mais deixa de render: o mais afastado da reta entre a econômica e a conservadora, com consumo e folga em escala de 0 a 1.",
    "conservadora": "A de maior folga dentro das faixas informadas.",
}


def pct(v):
    return f"{br(100 * v, 1)}%"


def cobertura(r):
    """(coberto, não coberto): o que a busca verificou."""
    red = r["resistencia_reduzida"]
    sim = "tombamento, deslizamento, excentricidade" + (" e tensão na base" if r["R"] else " na base") + "; tombamento, deslizamento, telas e união em cada junta"
    if red:
        sim += (f"; ruptura do solo sob a base, juntas e plano que corta os gabiões com c e tan φ divididos pelo mesmo fator (mínimo {br(r['FS_red'])})")
    nao = ("" if red else "<b>ruptura do solo sob a base com a resistência reduzida</b>, juntas nessa condição e plano que corta os gabiões (conferência desligada); ") + \
          "superfície de ruptura profunda, que passa por trás e por baixo do muro (estabilidade global); camada fraca abaixo da camada da base; deslocamentos; água; sismo"
    return sim + ".", nao + "."


def avisos(r):
    out = []
    t = r["talude"]
    if t and not t["ok"]:
        out.append(f"O talude atrás do muro tem FS próprio de {br(t['FS'])} (tan {br(t['phi'], 1)}° / tan {br(t['beta'], 1)}°), abaixo de {br(r['FS_red'])}. Nenhum muro corrige isso: "
                   "suavize o talude ou reforce o solo dele." + (" A conta não inclui a coesão do solo." if t["coesao"] else ""))
    if not r["resistencia_reduzida"]:
        out.append("A ruptura do solo sob a base com a resistência reduzida não foi verificada nesta busca. As opções podem ter FS global abaixo do exigido.")
    if not r["R"]:
        out.append("A capacidade de carga R não foi informada: a tensão na base não foi verificada.")
    if not r["opcoes"]:
        pior = max(r["reprovas"], key=r["reprovas"].get, default=None)
        out.append("Nenhum muro das faixas atende a tudo." + (f" O que mais reprovou: {pior.lower()} ({r['reprovas'][pior]} muros). Alargue a faixa da base ou do avanço." if pior else ""))
    else:
        lim = r["opcoes"][-1]["limites"]
        if lim:
            out.append(f"A opção conservadora está no máximo da faixa de {' e de '.join(lim)}. Pode haver muro com mais folga além dela, se a obra tiver espaço.")
        at = r["atual"]
        if at.get("ok") and at["x"] < r["opcoes"][0]["x"] - 1e-9:
            out.append("O muro atual atende e gasta menos que a opção econômica: a forma dele não sai destas faixas. Ele continua sendo uma opção.")
    if r["opcoes"] and not r["destaque"]["equilibrada"]:
        out.append("Não há opção equilibrada: " + ("a folga cresce por igual com o consumo." if len(r["opcoes"]) > 2 else "a fronteira tem menos de três muros."))
    return out


def miniatura(bruto, o):
    c = {"inclinacao": o["medidas"]["alfa"], "blocos": o["blocos"], "materiais": bruto["materiais"]}
    g = [b["pts"] for b in K.geometria(c)]
    ps = [p for b in g for p in b]
    x0, x1, y0, y1 = min(p[0] for p in ps), max(p[0] for p in ps), min(p[1] for p in ps), max(p[1] for p in ps)
    e, m = min(150 / (x1 - x0), 120 / (y1 - y0)), 6
    return D._svg((x1 - x0) * e + 2 * m, (y1 - y0) * e + 2 * m, [D._poli(b, lambda x: m + (x - x0) * e, lambda y: m + (y1 - y) * e, D.CINZA, "#1f2937", 1) for b in g])


def _marcas(a, b, n=6):
    """Valores redondos entre a e b."""
    p = 10 ** math.floor(math.log10((b - a) / n))
    p *= next(k for k in (1, 2, 5, 10) if (b - a) / (k * p) <= n)
    return [round(k * p, 6) for k in range(math.ceil(a / p - 1e-9), math.floor(b / p + 1e-9) + 1)], max(0, -math.floor(math.log10(p) + 1e-9))


def grafico(r, W=640, Hh=330):
    """Consumo × folga: todos os muros que atendem, a fronteira, as três opções e o muro atual."""
    ops, at = r["opcoes"], r["atual"]
    if not ops:
        return ""
    pts = [*map(tuple, r["nuvem"])] + ([(at["x"], at["folga"])] if at["itens"] else [])
    xs, ys = [p[0] for p in pts], [100 * p[1] for p in pts]
    a, b, c, d = min(xs), max(xs), min(0, *ys), max(ys)
    a, b = (a - 0.04 * (b - a or 1), b + 0.04 * (b - a or 1))
    c, d = (c - 0.05 * (d - c or 1) if c < 0 else c), d + 0.1 * (d - c or 1)
    ml, mt, mb = 56, 24, 44

    def X(x):
        return ml + (W - ml - 20) * (x - a) / (b - a)

    def Y(y):
        return mt + (Hh - mt - mb) * (d - 100 * y) / (d - c)
    o = []
    (mx, nx), (my, ny) = _marcas(a, b), _marcas(c, d)
    o += [f'<path d="M{X(x):.1f} {mt}V{Hh - mb}" stroke="#e5e7eb"/><text x="{X(x):.1f}" y="{Hh - mb + 14}" text-anchor="middle">{br(x, nx)}</text>' for x in mx]
    o += [f'<path d="M{ml} {Y(y / 100):.1f}H{W - 20}" stroke="#e5e7eb"/><text x="{ml - 6}" y="{Y(y / 100) + 4:.1f}" text-anchor="end">{br(y, ny)}</text>' for y in my]
    o.append(f'<path d="M{ml} {Y(0):.1f}H{W - 20}" stroke="#b91c1c" stroke-dasharray="5 3"/>')
    o.append(f'<text x="{(ml + W) / 2:.0f}" y="{Hh - 12}" text-anchor="middle">{"Custo (R$/m de muro)" if r["precos"] else "Volume de gabião (m³/m de muro)"}</text><text x="4" y="13">Folga da verificação mais apertada (%)</text>')
    o += [f'<circle cx="{X(x):.1f}" cy="{Y(y):.1f}" r="2.6" fill="#9ca3af"/>' for x, y in r["nuvem"]]
    o.append('<polyline fill="none" stroke="#374151" stroke-width="1.4" points="' + " ".join(f"{X(q['x']):.1f},{Y(q['folga']):.1f}" for q in ops) + '"/>')
    o += [f'<circle cx="{X(q["x"]):.1f}" cy="{Y(q["folga"]):.1f}" r="3.4" fill="#374151"/>' for q in ops]
    leg = [("#9ca3af", "muros que atendem"), ("#374151", "melhores para cada consumo"), ("#b91c1c", "limite: folga zero")]
    for k, n in r["destaque"].items():
        if n:
            q = ops[n - 1]
            o.append(f'<circle cx="{X(q["x"]):.1f}" cy="{Y(q["folga"]):.1f}" r="6.5" fill="{CORES[k]}" stroke="#fff" stroke-width="1.5"/>')
            leg.append((CORES[k], f"{NOMES[k].lower()}: folga {pct(q['folga'])}"))
    if at["itens"]:
        x, y = X(at["x"]), Y(at["folga"])
        o.append(f'<path d="M{x - 6:.1f} {y:.1f}L{x:.1f} {y - 6:.1f}L{x + 6:.1f} {y:.1f}L{x:.1f} {y + 6:.1f}Z" fill="#fff" stroke="#7c3aed" stroke-width="2.2"/>')
        leg.append(("#7c3aed", f"muro atual: folga {pct(at['folga'])}"))
    y = Hh + 6
    for i, (cor, t) in enumerate(leg):
        o.append(f'<rect x="{ml + 285 * (i % 2)}" y="{y + 17 * (i // 2) - 9}" width="11" height="11" fill="{cor}"/><text x="{ml + 285 * (i % 2) + 17}" y="{y + 17 * (i // 2)}">{t}</text>')
    return D._svg(W, y + 17 * ((len(leg) + 1) // 2), o)


def valor(v):
    if v["nome"].startswith("Excentricidade"):
        return f"{br(v['valor'], 3)} (máx. {br(v['exigido'], 3)})"
    return f"{'> 99' if v['valor'] > 99 else br(v['valor'])} (mín. {br(v['exigido'])})"


def gerar(r):
    d, e = M.Doc(), html.escape
    d(f'<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8"><title>Comparação de muros · {e(r["nome"])}</title><style>{M.CSS}.minis{{display:flex;flex-wrap:wrap;gap:12px;justify-content:center}}'
      f'.minis div{{width:165px;font-size:10pt;line-height:1.25}}</style></head><body><div class="capa"><h1>Comparação de muros de gabião</h1><p style="text-align:center">{e(r["nome"])}<br>{e(r["obra"])}<br>{time.strftime("%d/%m/%Y")}</p></div>')
    un, casas = ("R$/m", 0) if r["precos"] else ("m³/m", 2)
    d.h2("Objetivo e faixas")
    d.p(f"Comparar muros de {br(r['H'])} m de altura para o mesmo solo, terreno, sobrecarga e critérios. O estudo não elege a melhor solução: mostra o consumo e a folga de cada uma, para a escolha do projetista.")
    d.tab("Faixas estudadas", ["Medida", "Valores"], [[f"{rot} ({u})", "; ".join(br(v) for v in r["faixas"][k])] for k, rot, u, _ in busca.FAIXAS])
    d.p(f"Foram {r['combinacoes']} combinações e {r['muros']} muros diferentes; {r['passam_manual']} atendem ao cálculo manual e {r['passam']} atendem a todas as verificações desta busca. "
        f"As larguras são múltiplas de {br(r['modulo'])} m; cada combinação entra com as fiadas arredondadas para cima e para o múltiplo mais próximo.")
    if r["descartes"]:
        d.tab("Combinações que não formam muro", ["Motivo", "Quantidade"], [[e(k), n] for k, n in r["descartes"].items()])
    if r["reprovas"]:
        d.tab("Verificações que reprovaram muros", ["Verificação", "Muros"], sorted(([e(k), n] for k, n in r["reprovas"].items()), key=lambda x: -x[1]))
        d.p("Um muro pode reprovar em mais de uma verificação do cálculo manual. Nas de resistência reduzida, conta a primeira que reprovou.")
    d.h2("Critérios de comparação")
    d.p(CRITERIOS["folga"])
    for k, n in NOMES.items():
        d.p(f"<b>{n}:</b> {CRITERIOS[k][0].lower()}{CRITERIOS[k][1:]}")
    d.eq("folga = mín (valor obtido / valor exigido) − 1")
    sim, nao = cobertura(r)
    d.p(f"<b>Verificado:</b> {sim}")
    d.p(f"<b>Não verificado:</b> {nao}")
    if r["resistencia_reduzida"]:
        d.p("A ruptura do solo sob a base segue a EN 1997-1, anexo D, com carga inclinada e excêntrica, empuxo ativo por cunhas de tentativa na vertical do pé de trás e o fator de Davis (1968) para o solo com ψ &lt; φ'.")
    for a in avisos(r):
        d.p(f"<b>Atenção:</b> {e(a)}")
    ops = r["opcoes"]
    if ops:
        d.h2("Resultado")
        d.fig("Consumo e folga dos muros que atendem", grafico(r))
        nome = {}
        for k, n in r["destaque"].items():
            if n:
                nome.setdefault(n, []).append(NOMES[k])
        lin = lambda o, n: [n, br(o["medidas"].get("h", o["blocos"][0]["h"])), br(o["medidas"]["B"]), br(o["medidas"]["T"]), br(o["medidas"]["A"]), br(o["medidas"]["alfa"], 1), br(o["volume"]), br(o["tela"], 1),  # noqa: E731
                            *([br(o["custo"], 0)] if r["precos"] else []), pct(o["folga"]) if o["itens"] else "–", e(o.get("manda", "não calculado").lower())]
        d.tab("Opções da fronteira e muro atual", ["Opção", "Caixa h (m)", "Base (m)", "Topo (m)", "Avanço (m)", "α (°)", "Gabião (m³/m)", "Tela (m²/m)", *(["Custo (R$/m)"] if r["precos"] else []), "Folga", "Verificação mais apertada"],
              [*(lin(o, f"{o['n']}" + (f" {', '.join(nome[o['n']])}" if o["n"] in nome else "")) for o in ops), lin(r["atual"], "Muro atual")])
        d.p("Tela: contorno de cada fiada mais uma divisória a cada v; não conta as faces entre caixas lado a lado.")
        sel = [ops[n - 1] for n in sorted(nome)]
        mini = lambda o, t: f"<div>{miniatura({'materiais': r['materiais']}, o)}<b>{t}</b><br>de baixo para cima: {'; '.join(br(b['b']) for b in o['blocos'])} m</div>"  # noqa: E731
        d.fig("Forma dos muros em destaque e do atual (cada desenho na sua escala)", '<div class="minis">' + "".join(mini(o, ", ".join(nome[o["n"]])) for o in sel) + mini(r["atual"], "Muro atual") + "</div>")
        d.tab("Blocos dos muros em destaque: largura b e recuo a da frente (m)", ["Fiada", *(", ".join(nome[o["n"]]) for o in sel)],
              [[i + 1, *(f"{br(o['blocos'][i]['b'])} e {br(o['blocos'][i]['a'])}" if i < len(o["blocos"]) else "–" for o in sel)] for i in range(max(len(o["blocos"]) for o in sel))])
        todos = [*sel, r["atual"]]
        nomes = list(dict.fromkeys(v["nome"] for o in todos for v in o["itens"]))
        achar = lambda o, n: next((valor(v) for v in o["itens"] if v["nome"] == n), "–")  # noqa: E731
        d.tab("Valor de cada verificação", ["Verificação", *(", ".join(nome[o["n"]]) for o in sel), "Muro atual"], [[e(n), *(achar(o, n) for o in todos)] for n in nomes])
    d.h2("Referências")
    for t in ("ASSOCIAÇÃO BRASILEIRA DE NORMAS TÉCNICAS. <b>NBR 11682</b>: estabilidade de encostas. Rio de Janeiro: ABNT, 2009.",
              "DAVIS, E. H. Theories of plasticity and the failure of soil masses. In: LEE, I. K. (ed.). <b>Soil mechanics</b>: selected topics. London: Butterworths, 1968. p. 341-380.",
              "EUROPEAN COMMITTEE FOR STANDARDIZATION. <b>EN 1997-1</b>: Eurocode 7: geotechnical design, part 1: general rules. Brussels: CEN, 2004."):
        d(f'<p style="text-align:left">{t}</p>')
    d("</body></html>")
    return "".join(d.o)
