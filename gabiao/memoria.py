"""Memória de cálculo em HTML (texto em preto e branco, figuras coloridas, margens ABNT na impressão)."""
from __future__ import annotations

import html
import math
import time

from . import calculo as K
from . import desenho as D
from . import terreno as T
from .desenho import br

CSS = """
@page{size:A4;margin:3cm 2cm 2cm 3cm}
body{font-family:Arial,sans-serif;font-size:12pt;line-height:1.5;color:#000;max-width:17cm;margin:2cm auto;padding:0 12px}
h1{font-size:14pt;text-align:center;text-transform:uppercase}h2{font-size:12pt;text-transform:uppercase;margin-top:1.6em;break-after:avoid}
h3{font-size:12pt;break-after:avoid}p{text-align:justify;margin:.4em 0}table{border-collapse:collapse;width:100%;font-size:10pt;line-height:1.25;margin:.3em 0}
th,td{padding:3px 5px;text-align:right;border-bottom:1px solid #999}th{border-top:1.5px solid #000;border-bottom:1px solid #000}
tr:last-child td{border-bottom:1.5px solid #000}td:first-child,th:first-child{text-align:left}
.leg{font-size:10pt;text-align:center;margin:.8em 0 .2em}.fonte{font-size:10pt;text-align:center;margin:.1em 0 1em}
.eq{text-align:center;margin:.5em 0;font-family:'Cambria Math',Cambria,serif}.fig{text-align:center;break-inside:avoid}.fig svg,.fig img{max-width:100%}
.capa{text-align:center;margin-bottom:2em}b.nok{text-decoration:underline}
@media print{body{max-width:none;margin:0;padding:0}}
"""


class Doc:
    def __init__(self):
        self.o, self.nt, self.nf, self.ns, self.nq = [], 0, 0, 0, 0

    def __call__(self, s):
        self.o.append(s)

    def h2(self, t):
        self.ns += 1
        self(f"<h2>{self.ns} {t}</h2>")

    def p(self, t):
        self(f"<p>{t}</p>")

    def eq(self, t):
        self(f'<p class="eq">{t}</p>')

    def tab(self, titulo, cab, linhas, fonte="elaborado pelo programa"):
        self.nt += 1
        self(f'<p class="leg">Tabela {self.nt} – {titulo}</p><table><tr>' + "".join(f"<th>{c}</th>" for c in cab) + "</tr>"
             + "".join("<tr>" + "".join(f"<td>{v}</td>" for v in ln) + "</tr>" for ln in linhas)
             + f'</table><p class="fonte">Fonte: {fonte}.</p>')

    def fig(self, titulo, svg, fonte="elaborado pelo programa"):
        self.nf += 1
        self(f'<div class="fig"><p class="leg">Figura {self.nf} – {titulo}</p>{svg}<p class="fonte">Fonte: {fonte}.</p></div>')


def ok(b):
    return "atende" if b else '<b class="nok">NÃO ATENDE</b>'


def aviso_fundacao(f):
    """Por que os dois FS da fundação são diferentes e qual deles olhar."""
    fr = f.get("reduzida")
    if not fr:
        return ""
    return ((f"O FS de {br(f['FS'])} divide o R informado pela tensão na base: depende do valor de R digitado e não muda com o solo. "
             if f["R"] else "")
            + f"O FS de {br(fr['FS'])} sai do c e do φ do solo de fundação ({html.escape(fr["solo"] or "solo da base")}), divididos pelo mesmo fator "
            "até a base romper, com a carga inclinada e excêntrica (EN 1997-1, anexo D). São definições diferentes e não se comparam "
            "um a um. " + ("Ele fica abaixo do exigido: confira o R informado e a largura da base." if fr["FS"] < fr["req"] else
                          "O otimizador exige os dois."))


def quadro(r):
    """Linhas do quadro-resumo: (verificação, calculado, exigido, situação)."""
    e, f = r["externa"], r["fundacao"]
    out = [("Tombamento da base", f"FS = {br(e['tombamento']['FS'])}", f"≥ {br(e['tombamento']['req'])}", e["tombamento"]["ok"]),
           ("Deslizamento da base", f"FS = {br(e['deslizamento']['FS'])}", f"≥ {br(e['deslizamento']['req'])}", e["deslizamento"]["ok"]),
           ("Excentricidade na base", f"e/d = {br(f['e_rel'], 3)}", f"≤ {br(f['e_adm'], 3)}", f["ok_e"])]
    out.append(("Capacidade de carga da base", f"FS = {br(f['FS'])}", f"≥ {br(f['req'])}", f["ok"]) if f["R"] else
               ("Capacidade de carga da base", f"σ = {br(f['sigma'], 1)} kPa", "R não informado", None))
    fr = f.get("reduzida")
    if fr:                       # informativa: a aprovação do cálculo manual continua pelas verificações do GEO5
        out.append(("Ruptura do solo sob a base com a resistência reduzida (c e tan φ divididos pelo FS)", f"FS = {br(fr['FS'])}",
                    f"≥ {br(fr['req'])} no otimizador", fr["FS"] >= fr["req"]))
    for nome, pega in (("Tombamento nas juntas", lambda j: j["tombamento"]), ("Deslizamento nas juntas", lambda j: j["deslizamento"]),
                       ("Pressão lateral nas telas", lambda j: j["interna"].get("pressao")), ("Junta entre blocos", lambda j: j["interna"].get("junta"))):
        if r["juntas"]:
            vs = [(pega(j), j["junta"]) for j in r["juntas"]]
            ruins = [k for v, k in vs if v is None]
            if ruins:
                out.append((nome, f"junta {ruins[0]}: resultante fora da junta", "", False))
            else:
                v, k = min(vs, key=lambda x: x[0]["FS"])
                out.append((nome, f"FS = {br(v['FS'])} (junta {k})", f"≥ {br(v['req'])}", all(x[0]["ok"] for x in vs)))
    return out


def _forcas(d, titulo, forcas, origem):
    d.tab(titulo, ["Força", "F<sub>h</sub> (kN/m)", "F<sub>v</sub> (kN/m)", "x (m)", "y (m)", "M tomb. (kN·m/m)", "M resist. (kN·m/m)"],
          [[f["nome"], br(f["Fh"]), br(f["Fv"]), br(f["x"] - origem[0]), br(f["y"] - origem[1]),
            br(f["Fh"] * (f["y"] - origem[1])), br(f["Fv"] * (f["x"] - origem[0]))] for f in forcas])


def _tomb_desl(d, s, v, phi, c, mu, nome):
    t, h = v["tombamento"], v["deslizamento"]
    d.eq(f"FS<sub>tomb</sub> = M<sub>res</sub>/M<sub>tomb</sub> = {br(t['res'])}/{br(t['sol'])} = {br(t['FS'])} "
         f"{'≥' if t['ok'] else '&lt;'} {br(t['req'])} ({ok(t['ok'])})")
    d.eq(f"N = {br(s['N'])} kN/m; H = {br(s['H'])} kN/m; e = (M<sub>tomb</sub> − M<sub>res</sub> + N·d/2)/N = {br(s['e'], 3)} m")
    d.eq(f"FS<sub>desl</sub> = [N·tan φ + c·(d − 2e)]/(μ·H) = [{br(s['N'])}·tan {br(phi, 1)}° + {br(c, 1)}·"
         f"{br(max(s['d'] - 2 * max(s['e'], 0), 0))}]/({br(mu)}·{br(s['H'])}) = {br(h['FS'])} {'≥' if h['ok'] else '&lt;'} {br(h['req'])} ({ok(h['ok'])})")


def gerar(c, r, geo=None):
    d = Doc()
    esc = html.escape
    d(f'<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8"><title>Memória · {esc(c["nome"])}</title><style>{CSS}</style></head><body>')
    d(f'<div class="capa"><h1>Memória de cálculo<br>Muro de gabião</h1><p style="text-align:center">{esc(c["nome"])}'
      f'{"<br>" + esc(c["obra"]) if c["obra"] else ""}<br>{time.strftime("%d/%m/%Y")}</p></div>')
    d.h2("Objetivo e resultado")
    d.p(f"Verifica-se o muro de gabião de {len(c['blocos'])} blocos e altura H = {br(r['H'])} m ao tombamento, ao deslizamento e à "
        "tensão na base, e cada junta entre blocos ao tombamento, ao deslizamento, à pressão lateral nas telas e à união dos blocos. "
        f"<b>O muro {'atende a todas as verificações feitas' if r['ok'] else 'não atende a todas as verificações'}.</b>")
    d.tab("Quadro-resumo", ["Verificação", "Calculado", "Exigido", "Situação"],
          [[a, b, e, "não verificada" if s is None else ok(s)] for a, b, e, s in quadro(r)])
    d.h2("Dados de entrada")
    d.fig("Vista 3D do muro e do terreno", D.vista3d(c))
    d.fig("Seção do muro, perfil de solo e forças na base (tracejado: dorso de cálculo)", D.secao(c, r))
    d.p(f"Inclinação do muro (Gabion slope): α = {br(c['inclinacao'])}°. Terreno (Terrain): {esc(T.descricao(c['terreno']))}. "
        f"Sobrecarga (Surcharge): q = {br(c['q'])} kPa. A resistência do solo na frente do muro foi desprezada. "
        "Muro drenado, sem pressão de água.")
    d.tab("Blocos (Geometry), do mais baixo para o mais alto", ["Bloco", "largura b (m)", "altura h (m)", "deslocamento a (m)", "material"],
          [[i, br(b["b"]), br(b["h"]), br(b["a"]), esc(c["materiais"][b["material"] - 1]["nome"])] for i, b in enumerate(c["blocos"], 1)])
    d.tab("Materiais dos gabiões (Material)", ["Material", "γ (kN/m³)", "φ (°)", "c (kPa)", "R<sub>t</sub> (kN/m)", "v (m)", "R<sub>s</sub> (kN/m)"],
          [[esc(m["nome"])] + [br(m[k]) for k in ("gamma", "phi", "c", "Rt", "v", "Rs")] for m in c["materiais"]])
    d.p("R<sub>t</sub>: resistência à tração da tela; v: distância entre as divisões verticais; R<sub>s</sub>: resistência da união.")
    d.tab("Camadas de solo (Soils e Profile), a partir do topo do muro", ["Camada", "espessura (m)", "γ (kN/m³)", "φ (°)", "c (kPa)", "δ (°)"],
          [[esc(m["nome"]), br(m["espessura"])] + [br(m[k]) for k in ("gamma", "phi", "c", "delta")] for m in c["camadas"]])
    # ---------------------------------------------------------------- empuxo
    em = r["empuxo"]
    d.h2("Empuxo ativo")
    d.p(f"Adota-se a teoria de Coulomb sobre o dorso retilíneo, a reta que liga o canto de trás do topo ao canto de trás da base, com "
        f"inclinação α<sub>d</sub> = {br(em['alfa'])}° em relação à vertical e altura de {br(em['H'])} m. "
        + ("O peso do solo entre os degraus e essa reta foi somado às forças." if r["solo_degraus"] else
           "O peso do solo entre os degraus e essa reta foi desprezado."))
    if c["beta"] is not None:
        d.eq("K<sub>a</sub> = cos²(φ − α<sub>d</sub>) / {cos²α<sub>d</sub>·cos(α<sub>d</sub> + δ)·[1 + √(sen(φ + δ)·sen(φ − β)/(cos(α<sub>d</sub> + δ)·cos(α<sub>d</sub> − β)))]²}")
        d.eq("σ<sub>a</sub> = K<sub>a</sub>·σ<sub>z</sub> − 2·c·K<sub>ac</sub> ≥ 0 (solo);  σ<sub>q</sub> = K<sub>a</sub>·q (sobrecarga)")
        d.p("As duas tensões atuam inclinadas δ + α<sub>d</sub> em relação à horizontal.")
        vistos = {}
        for t in em["trechos"]:
            vistos.setdefault(t["camada"], t)
        d.tab("Coeficientes de empuxo ativo", ["Camada", "δ (°)", "K<sub>a</sub>", "K<sub>ac</sub>"],
              [[esc(k), br(t["delta"]), br(t["Ka"], 4), br(t["Kac"], 4)] for k, t in vistos.items()])
    else:
        d.p("Como o terreno tem quebras, cada trecho reto do terreno, de inclinação β<sub>i</sub>, é prolongado até o dorso, que ele corta "
            "na profundidade z<sub>i</sub>. Cada reta dá uma tensão de Coulomb:")
        d.eq("σ<sub>i</sub>(z) = K<sub>a</sub>(β<sub>i</sub>)·γ·(z − z<sub>i</sub>) − 2·c·K<sub>ac</sub> ≥ 0;  σ<sub>q,i</sub> = K<sub>a</sub>(β<sub>i</sub>)·q")
        d.p("Percorrem-se os trechos da crista para trás: um trecho mais íngreme que o anterior aumenta a tensão (vale a maior) e um menos "
            "íngreme a limita (vale a menor). Trecho com β<sub>i</sub> &gt; φ entra com β = φ e K<sub>a</sub>·tan β<sub>i</sub>/tan φ.")
        if any(t.get("corda") for t in em["trechos"]):
            d.p("Neste terreno, o segundo talude vem depois de um patamar. Do início da faixa em que manda o patamar até o fim da faixa em que manda "
                "o segundo talude, a tensão do solo foi ligada por uma linha reta, e a sobrecarga entrou com o K<sub>a</sub> do segundo talude. "
                "Essa ligação reproduz os relatórios do GEO5 e dá mais empuxo que a envoltória, a favor da segurança.")
        nomes = {"max": "vale a maior", "min": "vale a menor"}
        d.tab("Retas do terreno na primeira camada", ["Trecho", "β<sub>i</sub> (°)", "z<sub>i</sub> (m)", "K<sub>a</sub>", "Regra"],
              [[i, br(b), br(z), br(f * K.coef_ativo(c["camadas"][0]["phi"], c["camadas"][0]["delta"], b, em["alfa"])[0], 4),
                "primeiro trecho" if i == 1 else nomes[modo]]
               for i, (z, b, f, modo) in enumerate(K.retas_terreno(c, c["camadas"][0]["phi"], em["alfa"]), 1)])
    if c["k_min"]:
        d.p(f"Aplica-se a pressão mínima (Consider the minimum pressure) à componente horizontal do solo: σ<sub>h</sub> = máx(σ<sub>a</sub>·cos(δ + α<sub>d</sub>); k·σ<sub>z</sub>), com k = {br(c['k_min'])}. A componente vertical é σ<sub>a</sub>·sen(δ + α<sub>d</sub>).")
    d.fig("Componente horizontal das tensões no dorso de cálculo", D.diagrama(r))
    # ---------------------------------------------------------------- base
    d.h2("Verificação da base (Verification)")
    d.p("Momentos em torno do canto inferior da frente do bloco 1; F<sub>h</sub> positivo empurra o muro para a frente e F<sub>v</sub> "
        "positivo aponta para baixo.")
    _forcas(d, "Forças na base", r["forcas"], (0, 0))
    s, k = r["esforcos"], r["contato"]
    d.p(f"Contato base-solo (Foundation): φ = {br(k['phi'])}° e c = {br(k['c'])} kPa, {esc(k['origem'])}.")
    _tomb_desl(d, s, r["externa"], k["phi"], k["c"], c["mu"], "base")
    d.h2("Tensão na base (Bearing capacity)")
    f = r["fundacao"]
    d.eq(f"σ = N/(d − 2|e|) = {br(s['N'])}/({br(s['d'])} − 2·{br(abs(s['e']), 3)}) = {br(f['sigma'])} kPa")
    d.eq(f"|e|/d = {br(f['e_rel'], 3)} {'≤' if f['ok_e'] else '&gt;'} {br(f['e_adm'], 3)} ({ok(f['ok_e'])})")
    if f["R"]:
        d.eq(f"FS = R/σ = {br(f['R'])}/{br(f['sigma'])} = {br(f['FS'])} {'≥' if f['ok'] else '&lt;'} {br(f['req'])} ({ok(f['ok'])})")
    else:
        d.p("<b>A capacidade de carga do solo de fundação não foi informada; esta verificação não foi feita.</b>")
    fr = f.get("reduzida")
    if fr:
        d.eq(f"FS com a resistência reduzida = {br(fr['FS'])} (exigido no otimizador: {br(fr['req'])})")
        d.p(aviso_fundacao(f))
    # ---------------------------------------------------------------- juntas
    if r["juntas"]:
        d.h2("Juntas entre blocos (Dimensioning)")
        d.p("Em cada junta consideram-se os blocos acima dela e o empuxo do topo do muro até a junta. Com N, H e e na junta, o bloco de baixo "
            "(altura h, malha com divisões a cada v) recebe a pressão lateral T:")
        d.eq("σ = η·N/(B − 2e) + γ·h·cos α/2;  η = 1 − a/(h·tan φ) ≥ 0 (a: recuo do bloco de cima; e só reduz a largura quando a resultante vai para a frente)")
        d.eq("  T = 0,5·σ·K<sub>r</sub> + 0,5·(σ·K<sub>a</sub> − 2c√K<sub>a</sub>)")
        d.eq("K<sub>r</sub> = 1 − sen φ;  K<sub>a</sub> = tan²(45° − φ/2);  D<sub>total</sub> = h/v + 1;  D<sub>upp</sub> = 1")
        d.eq("F<sub>s</sub> = T·h·cos α/D<sub>total</sub>;  F<sub>t</sub> = F<sub>s</sub> + máx(0; Q − Q<sub>tr</sub>)/D<sub>upp</sub>;  Q<sub>tr</sub> = (N·tan φ + c·B)/γ<sub>f</sub>")
        for j in r["juntas"]:
            d(f"<h3>Junta {j['junta']} (entre os blocos {j['junta']} e {j['junta'] + 1})</h3>")
            org = r["blocos"][j["junta"]]["pts"][0]
            _forcas(d, f"Forças na junta {j['junta']} (coordenadas a partir do canto da frente da junta)", j["forcas"], org)
            m = c["materiais"][c["blocos"][j["junta"] - 1]["material"] - 1]
            _tomb_desl(d, j["esforcos"], j, m["phi"], m["c"], c["mu"], "junta")
            i = j["interna"]
            if "erro" in i:
                d.p(f"<b>{esc(i['erro'])}: a junta não atende.</b>")
                continue
            d.eq(f"η = {br(i['red'], 3)}; σ = {br(i['sigma'])} kPa; T = {br(i['T'])} kPa; D<sub>total</sub> = {br(i['Dtotal'])}; Q<sub>tr</sub> = {br(i['Qtr'])} kN/m")
            d.eq(f"Pressão lateral: R<sub>s</sub>/F<sub>s</sub> = {br(i['pressao']['res'])}/{br(i['Fs'])} = {br(i['pressao']['FS'])} (exigido {br(i['pressao']['req'])}; {ok(i['pressao']['ok'])})")
            d.eq(f"Junta: R<sub>t</sub>/F<sub>t</sub> = {br(i['junta']['res'])}/{br(i['Ft'])} = {br(i['junta']['FS'])} (exigido {br(i['junta']['req'])}; {ok(i['junta']['ok'])})")
    # ---------------------------------------------------------------- GEO5
    if geo:
        d.h2("Conferência no GEO5 2024 (Gabion)")
        d.p("O mesmo muro foi montado no módulo Gabion, com o conjunto de configurações Brasil e "
            + ("o dorso retilíneo (straight back of the wall)." if c["dorso"] == "reto" else "o dorso real (standard approach)."))
        if c["dorso"] == "real":
            d.p("O cálculo próprio usa o dorso retilíneo; por isso os valores abaixo não precisam coincidir.")
        d.tab("Cálculo próprio e GEO5", ["Grandeza", "Próprio", "GEO5", "Diferença"],
              [[esc(l["nome"]), br(l["proprio"], l["casas"]), br(l["geo5"], l["casas"]),
                "–" if l["dif"] is None else br(100 * l["dif"], 1) + "%"] for l in geo["linhas"]], "programa e relatório do GEO5")
        for t in geo.get("avisos", []):
            d.p(f"<b>{esc(t)}</b>")
        for nome, b64 in geo.get("fotos", []):
            d.fig(nome, f'<img src="data:image/png;base64,{b64}">', "GEO5 2024")
    d.h2("Limites desta memória")
    d.p("Não estão incluídos: estabilidade global do talude, recalques, pressão de água atrás do muro, sismo e malha estendida para dentro "
        "do reaterro (Mesh extension). Essas verificações devem ser feitas à parte quando se aplicarem.")
    d("<h2>Referências</h2><p>FINE. <b>GEO5 Online Help</b>: Active Earth Pressure – The Coulomb Theory; Verification – Safety Factor; "
      "Internal Stability of a Gabion Wall – Safety Factor. Disponível em: https://www.finesoftware.eu/help/geo5/en/.</p></body></html>")
    return "".join(d.o)
