"""Memória de cálculo do muro de gabião no PLAXIS 2D (HTML, mesmo formato da memória analítica)."""
from __future__ import annotations

import base64
import html
import time
from pathlib import Path

from .. import desenho as D
from .. import memoria as MA
from .. import terreno as T
from ..desenho import br
from . import desenho as DP
from . import modelo as M
from . import plano
from . import verificar as V
from .entrada import CAMPOS, MALHAS

ok = MA.ok


def _img(arq):
    return f'<img src="data:image/png;base64,{base64.b64encode(Path(arq).read_bytes()).decode()}">'


def _num(v, n=2):
    return br(v, n) if isinstance(v, (int, float)) else html.escape(str(v))


def _sit(s):
    return "não verificada" if s is None else ok(s)


def gerar(c, r, geo, info=None, lido=None, v=None):
    d, esc, p = MA.Doc(), html.escape, c["plaxis"]
    prog = "elaborado pelo programa"
    d(f'<!DOCTYPE html><html lang="pt-BR"><head><meta charset="utf-8"><title>Memória · {esc(c["nome"])}</title><style>{MA.CSS}</style></head><body>')
    d(f'<div class="capa"><h1>Memória de cálculo<br>Muro de gabião no PLAXIS 2D</h1><p style="text-align:center">{esc(c["nome"])}'
      f'{"<br>" + esc(c["obra"]) if c["obra"] else ""}<br>{time.strftime("%d/%m/%Y")}</p></div>')
    # ---------------------------------------------------------------- resultado
    d.h2("Objetivo e resultado")
    d.p(f"Analisa-se o muro de gabião de {len(c['blocos'])} blocos e altura H = {br(geo['H'])} m pelo método dos elementos finitos, com a construção em "
        "etapas e a segurança do conjunto obtida pela redução da resistência (fase Safety).")
    if v:
        d.p(f"<b>{'O muro atende a todas as verificações feitas.' if v['ok'] else 'Faltaram resultados do PLAXIS: a verificação está incompleta.' if v['incompleto'] else 'O muro não atende a todas as verificações.'}</b>")
        d.tab("Quadro-resumo dos resultados do PLAXIS", ["Verificação", "Calculado", "Exigido", "Situação"], [[a, b, e, _sit(s)] for a, b, e, s in V.quadro(c, v)])
        for t in v["avisos"]:
            d.p(f"<b>Atenção:</b> {esc(t)}")
    else:
        d.p("<b>O PLAXIS não foi calculado nesta memória: ela traz só os dados, o modelo previsto e o cálculo analítico.</b>")
    # ---------------------------------------------------------------- dados
    d.h2("Dados de entrada")
    d.fig("Vista 3D do muro e do terreno", D.vista3d(c))
    d.fig("Seção do muro e perfil de solo", D.secao(c))
    d.p(f"Inclinação do muro para dentro do terreno: {br(c['inclinacao'])}°. Terreno: {esc(T.descricao(c['terreno']))}. Sobrecarga: q = {br(c['q'])} kPa "
        "por metro de terreno, medido sobre a superfície. Muro drenado, sem pressão de água.")
    d.tab("Blocos, do mais baixo para o mais alto", ["Bloco", "largura b (m)", "altura h (m)", "recuo a (m)", "material"],
          [[i, br(b["b"]), br(b["h"]), br(b["a"]), esc(c["materiais"][b["material"] - 1]["nome"])] for i, b in enumerate(c["blocos"], 1)])
    d.tab("Camadas de solo, a partir do topo do muro", ["Camada", "espessura (m)", "γunsat (kN/m³)", "γsat (kN/m³)", "E' (MPa)", "ν", "c' (kPa)", "φ' (°)", "ψ (°)", "δ (°)"],
          [[esc(m["nome"]), "até o fundo" if i == len(c["camadas"]) else br(m["espessura"])] + [br(m[k]) for k in ("gamma", "gamma_sat", "E", "nu", "c", "phi", "psi", "delta")] for i, m in enumerate(c["camadas"], 1)])
    if any(not m["psi_informado"] for m in c["camadas"]):
        d.p("Dilatancy angle ψ não informado: ψ = máx(φ' − 30°; 0) (BOLTON, 1986).")
    d.tab("Gabiões", ["Material", "γ (kN/m³)", "φ (°)", "c (kPa)", "R<sub>t</sub> (kN/m)", "v (m)", "R<sub>s</sub> (kN/m)"],
          [[esc(m["nome"])] + [br(m[k]) for k in ("gamma", "phi", "c", "Rt", "v", "Rs")] for m in c["materiais"]])
    d.tab("Opções do modelo", ["Campo", "Valor", "Unidade"], [[esc(rot), "calculada" if p[k] is None and k in ("c_gabiao", "sigt_gabiao") else "não informado" if p[k] is None else _num(p[k], 0 if k.startswith("passos") else 2), esc(un) or "–"] for k, rot, un, *_ in CAMPOS])
    # ---------------------------------------------------------------- parâmetros calculados
    d.h2("Parâmetros calculados para o modelo")
    if p["modelo_gabiao"] == "Mohr-Coulomb":
        d.p("O bloco é tratado como um material só (pedra e tela) no modelo Mohr-Coulomb. O atrito é o da pedra, e o confinamento da tela entra como coesão "
            "(BATHURST; RAJAGOPAL, 1993, conforme GRODECKI, 2025):")
        d.eq("ε<sub>c</sub> = [1 − √(1 − ε<sub>a</sub>)]/(1 − ε<sub>a</sub>);  M = R<sub>t</sub>/ε<sub>a</sub>")
        d.eq("Δσ<sub>3</sub> = 2·M·ε<sub>c</sub>/[d·(1 − ε<sub>a</sub>)];  c<sub>r</sub> = (Δσ<sub>3</sub>/2)·tan(45° + φ/2);  c'<sub>ref</sub> = c + c<sub>r</sub>")
        for g, m in zip(c["gabioes"], c["materiais"]):
            if g["informada"]:
                d.p(f"{esc(g['nome'])}: c'<sub>ref</sub> = {br(g['c_ref'])} kPa, valor informado. Pela conta acima seria {br(m['c'] + g['cr'])} kPa.")
                continue
            d.eq(f"{esc(g['nome'])}: ε<sub>c</sub> = {br(g['ec'], 4)}; M = {br(m['Rt'])}/{br(g['ea'], 3)} = {br(g['M'], 1)} kN/m; d = {br(g['d'])} m (menor dimensão da caixa)")
            d.eq(f"Δσ<sub>3</sub> = 2·{br(g['M'], 1)}·{br(g['ec'], 4)}/[{br(g['d'])}·(1 − {br(g['ea'], 3)})] = {br(g['ds3'])} kPa")
            d.eq(f"c<sub>r</sub> = ({br(g['ds3'])}/2)·tan(45° + {br(m['phi'])}°/2) = {br(g['cr'])} kPa;  c'<sub>ref</sub> = {br(m['c'])} + {br(g['cr'])} = {br(g['c_ref'])} kPa")
        d.p("A tela também dá tração ao bloco (Tensile strength do Tension cut-off): a resistência de uma tela dividida pela menor dimensão da caixa, limitada ao vértice do critério de Mohr-Coulomb.")
        d.eq("σ<sub>t</sub> = mín(R<sub>t</sub>/d; c'<sub>ref</sub>/tan φ)")
        for g, m in zip(c["gabioes"], c["materiais"]):
            if g["sigt_informada"]:
                d.p(f"{esc(g['nome'])}: σ<sub>t</sub> = {br(g['sigt'])} kPa, do valor informado.")
            else:
                d.eq(f"{esc(g['nome'])}: σ<sub>t</sub> = mín({br(m['Rt'])}/{br(g['d'])}; {br(g['c_ref'])}/tan {br(m['phi'])}°) = mín({br(m['Rt'] / g['d'])}; {br(g['apice'])}) = {br(g['sigt'])} kPa")
    else:
        d.p("O bloco foi modelado como Linear Elastic: ele não rompe por dentro. A resistência da tela é verificada à parte, junta por junta.")
    d.p("Contato das costas com o solo, em cada camada:")
    d.eq("R<sub>inter</sub> = tan δ/tan φ';  φ<sub>i</sub> = δ;  c<sub>i</sub> = R<sub>inter</sub>·c';  E<sub>i</sub> = R<sub>inter</sub>²·E'")
    d.tab("Contato das costas", ["Camada", "R<sub>inter</sub>", "φ<sub>i</sub> (°)", "c<sub>i</sub> (kPa)"], [[esc(m["nome"]), br(m["Rinter"], 3), br(m["delta"]), br(m["Rinter"] * m["c_modelo"], 3)] for m in c["camadas"]])
    d.p(f"Juntas entre blocos: tan φ<sub>j</sub> = R<sub>inter</sub>·tan φ, com R<sub>inter</sub> = {br(p['R_junta'])}; "
        + "; ".join(f"{esc(g['nome'])}: φ<sub>j</sub> = {br(g['phi_junta'])}°" for g in c["gabioes"]) + f"; coesão da amarração {br(p['c_junta'])} kPa.")
    if any(m["c"] < p["c_min"] for m in c["camadas"]):
        d.p(f"Camadas com c' menor que {br(p['c_min'])} kPa entraram com esse valor (Coesão mínima do solo).")
    # ---------------------------------------------------------------- modelo
    d.h2("Modelo no PLAXIS, passo a passo")
    x0, y0, x1, y1 = geo["contorno"]
    d.fig("Modelo: clusters, fases de ativação e Interfaces", DP.modelo(c, geo))
    d.p(f"<b>1. Project properties.</b> Model: Plane strain; Elements: 15-Noded; kN, m, day. Model contour: x de {br(x0)} a {br(x1)} m e y de {br(y0)} a {br(y1)} m "
        f"({br(p['k_frente'])}·H à frente, {br(p['k_tras'])}·H atrás e {br(p['k_fundo'])}·H abaixo da base).")
    d.p("<b>2. Material sets.</b> Todos com Drainage type Drained.")
    d.tab("Conjuntos de dados (Soil and interfaces)", ["Identification", "uso", "Material model", "γunsat", "γsat", "E'ref (kPa)", "ν", "c'ref (kPa)", "φ' (°)", "ψ (°)"],
          [[esc(f"{m['id']} {m['nome']}"), m["uso"], m["modelo"], br(m["gammaUnsat"]), br(m["gammaSat"]), br(m["ERef"], 0), br(m["nu"])] + [br(m[k]) if k in m else "–" for k in ("cRef", "phi", "psi")] for m in M.materiais(c)])
    d.p("<b>3. Structures.</b> Um polígono (Create soil polygon) por bloco e por faixa de reaterro; uma Interface na base, em cada junta e nas costas do muro, com "
        "Material mode Custom e o conjunto de dados da tabela a seguir; Line load sobre o terreno com q<sub>y</sub> = −q·cos β, "
        "sendo β a inclinação do trecho: q é por metro na horizontal e o PLAXIS conta a carga por metro da linha.")
    d.tab("Interfaces", ["Contato", "início (x; y)", "fim (x; y)", "Material", "Fase"],
          [[{"base": "Base", "junta": f"Junta {q.get('junta')}", "costas": f"Costas do bloco {q.get('bloco')}"}[q["tipo"]], f"({br(q['a'][0])}; {br(q['a'][1])})", f"({br(q['b'][0])}; {br(q['b'][1])})", M.material_do(q), f"F{q['fase']:02d}"] for q in geo["contatos"]])
    d.p(f"<b>4. Flow conditions.</b> Nível d'água global no fundo do modelo (y = {br(y0)} m): sem pressão de água.")
    d.p(f"<b>5. Mesh.</b> Element distribution {p['malha']} (Relative element size {br(MALHAS[p['malha']], 2)}).")
    d.p("<b>6. Staged construction.</b> A Initial phase usa Gravity loading, só com o terreno abaixo da base. Os deslocamentos são zerados em F01.")
    linhas = [["Initial phase", "terreno de fundação", "Gravity loading"]] + [[f"F{k:02d}", esc(n), "Plastic"] for k, n in enumerate(geo["fases"], 1)] + [[f"F{len(geo['fases']) + 1:02d}", "redução de c e φ, com deslocamentos zerados", "Safety"]]
    if info:
        linhas = [ln + [("calculada, Arc-length control desligado" if f.get("sem_arco") else "calculada") if f["ok"] else "não terminou"] for ln, f in zip(linhas, info["fases"])]
    d.tab("Fases", ["Fase", "O que é ativado", "Calculation type"] + (["Situação"] if info else []), linhas)
    if info and any(f.get("sem_arco") for f in info["fases"]):
        d.p("Nas fases marcadas, o PLAXIS parou com a mensagem “Load advancement procedure fails, try manual control”: o avanço automático da carga falhou, sem ruptura do solo. "
            "Como indica o Reference Manual 2D (item 7.8.2), a fase foi recalculada com o Arc-length control desligado e Max load fraction per step 0,02, e chegou ao carregamento completo.")
    refeita = next((f["passos_refeita"] for f in info["fases"] if f.get("passos_refeita")), None) if info else None
    if refeita:
        d.p(f"Com Max steps = {p['passos_safety']}, a fase Safety usou todos os passos e o último não atingiu a precisão (código 110, “Accuracy condition not reached in last step”). "
            f"Como indica o Reference Manual 2D, ela foi recalculada com mais passos: Max steps = {refeita}.")
    # ---------------------------------------------------------------- resultados
    if v:
        fonte = "PLAXIS 2D"
        d.h2("Resultados do PLAXIS")
        d.eq(f"ΣM<sub>sf</sub> = {br(v['FS'], 3)} {'≥' if v['ok_FS'] else '&lt;'} {br(p['FS_global'])} ({ok(v['ok_FS'])})")
        if lido["curva"]:
            d.fig("ΣMsf na fase Safety", DP.curva(lido), fonte)
        if lido["face"]:
            d.fig("Deslocamento horizontal da face da frente, por fase", DP.face(lido), fonte)
        if v.get("u"):
            u = v["u"]
            d.p(f"Maior deslocamento horizontal: {br(abs(u['mm']), 1)} mm {'para fora do' if u['mm'] < 0 else 'para dentro do'} terreno, em y = {br(u['y'])} m, na fase {esc(u['fase'])} "
                f"({br(u['pct'])}% de H). No topo, ao fim da obra: {br(u['topo_mm'], 1)} mm.")
        for f in lido["prints"]:
            d.fig(esc(f["legenda"]), _img(f["arquivo"]), "PLAXIS 2D Output")
        b = v["base"]
        d.h2("Base do muro, com as forças do PLAXIS")
        if b:
            d.fig("Tensões no contato da base ao fim da obra", DP.tensao(lido["contatos"]["0"], "Base"), fonte)
            d.p("A tensão normal e o atrito lidos na Interface da base são somados ao longo da largura d. O momento da tensão normal em torno da frente, M<sub>N</sub>, dá a posição da resultante.")
            d.eq(f"N = ∫σ'<sub>n</sub> ds = {br(b['N'])} kN/m;  H = ∫τ ds = {br(b['H'])} kN/m;  d = {br(b['d'])} m")
            d.eq(f"e = d/2 − M<sub>N</sub>/N = {br(b['e'], 3)} m;  |e|/d = {br(b['e_rel'], 3)} {'≤' if b['ok_e'] else '&gt;'} {br(c['e_adm'], 3)} ({ok(b['ok_e'])})")
            _desl(d, b, c)
            d.eq(f"σ = N/(d − 2|e|) = {br(b['sigma'])} kPa; maior tensão lida: {br(b['smax'])} kPa")
            if b["cap"]:
                k = b["cap"]
                d.eq(f"FS = R/σ = {br(c['R'])}/{br(b['sigma'])} = {br(k['FS'])} {'≥' if k['ok'] else '&lt;'} {br(k['req'])} ({ok(k['ok'])})")
            else:
                d.p("<b>A capacidade de carga R não foi informada; a tensão na base não foi verificada à parte.</b> A ruptura da fundação está incluída no ΣMsf.")
            f = next((x for x in r["empuxo"]["forcas"] if x["nome"] == "Empuxo ativo"), None)
            q = next((x for x in r["empuxo"]["forcas"] if x["nome"] == "Sobrecarga"), None)
            d.tab("Comparação com o cálculo analítico na base", ["Grandeza", "PLAXIS", "Analítico (Coulomb)"],
                  [["Força horizontal total (kN/m)", br(b["Fh"]), br((f["Fh"] if f else 0) + (q["Fh"] if q else 0))], ["N (kN/m)", br(b["N"]), br(r["esforcos"]["N"])], ["H (kN/m)", br(b["H"]), br(r["esforcos"]["H"])],
                   ["e/d", br(b["e_rel"], 3), br(r["fundacao"]["e_rel"], 3)], ["σ (kPa)", br(b["sigma"]), br(r["fundacao"]["sigma"])], ["FS ao deslizamento", br(b["desl"]["FS"]), br(r["externa"]["deslizamento"]["FS"])]])
            d.p("Os dois não precisam coincidir. No PLAXIS o empuxo depende do quanto o muro se move, e o solo sobre os degraus de trás pesa sobre o muro; no cálculo analítico, o empuxo é o ativo e esse peso é desprezado.")
        else:
            d.p("<b>As tensões da base não foram lidas no Output; a base não foi verificada à parte.</b>")
        d.h2("Juntas entre blocos, com as forças do PLAXIS")
        d.p("O PLAXIS não verifica a tela nem a união das caixas. Com N, H e e lidos na Interface de cada junta, o bloco de baixo recebe a pressão lateral T:")
        d.eq("σ = η·N/(B − 2e) + γ·h·cos α/2;  η = 1 − a/(h·tan φ) ≥ 0;  T = 0,5·σ·K<sub>r</sub> + 0,5·(σ·K<sub>a</sub> − 2c√K<sub>a</sub>)")
        d.eq("K<sub>r</sub> = 1 − sen φ;  K<sub>a</sub> = tan²(45° − φ/2);  F<sub>s</sub> = T·h·cos α/D<sub>total</sub>, com D<sub>total</sub> = h/v + 1")
        d.eq("F<sub>t</sub> = F<sub>s</sub> + máx(0; H − (N·tan φ + c·B)/γ<sub>f</sub>);  FS = R<sub>s</sub>/F<sub>s</sub> e R<sub>t</sub>/F<sub>t</sub>")
        d.tab("Esforços e deslizamento nas juntas", ["Junta", "N (kN/m)", "H (kN/m)", "e (m)", "φ<sub>j</sub> (°)", "FS desl.", "Situação"],
              [[j["junta"], br(j["N"]), br(j["H"]), br(j["e"], 3), br(j["phi"]), br(j["desl"]["FS"]), ok(j["desl"]["ok"])] if j else [k, "não lida"] + [""] * 5 for k, j in enumerate(v["juntas"], 1)])
        d.tab("Telas e união dos blocos", ["Junta", "σ (kPa)", "T (kPa)", "F<sub>s</sub> (kN/m)", "R<sub>s</sub>/F<sub>s</sub>", "F<sub>t</sub> (kN/m)", "R<sub>t</sub>/F<sub>t</sub>", "Situação"],
              [[j["junta"], "resultante fora da junta"] + [""] * 5 + [ok(False)] if "erro" in j["tela"] else
               [j["junta"], br(j["tela"]["sigma"]), br(j["tela"]["T"]), br(j["tela"]["Fs"]), br(j["tela"]["pressao"]["FS"]), br(j["tela"]["Ft"]), br(j["tela"]["junta"]["FS"]), ok(j["tela"]["ok"])] for j in v["juntas"] if j])
    # ---------------------------------------------------------------- analítico
    pl = plano.calcular(c, geo)
    if pl:
        d.h2("Plano inclinado que corta os gabiões")
        d.p("Conferência independente do ΣMsf, por equilíbrio limite. Um plano sai da face da frente, corta os gabiões e chega às costas do muro. Acima dele andam os blocos, "
            "o reaterro sobre os degraus e a sobrecarga; atrás age o empuxo ativo horizontal E, achado por cunhas de tentativa. O FS divide c e tan φ, como na fase Safety. "
            "Como ψ é menor que φ, as resistências são multiplicadas pelo fator de Davis (DAVIS, 1968).")
        d.eq("k = cos ψ·cos φ/(1 − sen φ·sen ψ);  c* = k·c'<sub>ref</sub>;  tan φ* = k·tan φ")
        d.eq("N = W·cos α − E·sen α;  T = W·sen α + E·cos α;  FS = (N·tan φ* + c*·L)/T")
        d.fig("Plano crítico e forças na parte que se move", DP.plano(c, geo, pl), prog)
        d.eq(f"Plano crítico: ({br(pl['a'][0])}; {br(pl['a'][1])}) a ({br(pl['b'][0])}; {br(pl['b'][1])}) m; α = {br(pl['alfa'], 1)}°; L = {br(pl['L'])} m")
        d.eq(f"W = {br(pl['W'], 1)} kN/m; E = {br(pl['P'], 1)} kN/m; N = {br(pl['N'], 1)} kN/m; T = {br(pl['T'], 1)} kN/m")
        d.eq(f"FS = ({br(pl['N'], 1)}·{br(pl['tan'], 3)} + {br(pl['cL'], 1)})/{br(pl['T'], 1)} = {br(pl['FS'])}")
        d.p("E é calculado com o φ' do solo dividido pelo mesmo FS, por isso a conta é feita por tentativas."
            + (f" O PLAXIS deu ΣMsf = {br(v['FS'], 3)}. O PLAXIS testa todas as formas de ruptura; esta conta, só os planos que cortam os gabiões." if v and v["FS"] else "")
            + (" A terra da frente não entra nesta conta." if geo["tem_frente"] else ""))
        if pl["FS"] < p["FS_global"]:
            d.p(f"<b>Este FS é menor que o ΣMsf mínimo de {br(p['FS_global'])}: o próprio gabião pode romper em diagonal.</b> O que mais aumenta a resistência é alargar os blocos de baixo, "
                "usar tela com R<sub>t</sub> maior ou uma caixa mais baixa, ou comprovar φ e ψ maiores para a pedra.")
    fu = plano.fundacao(c, geo)
    if fu:
        d.h2("Capacidade de carga da fundação")
        d.p("Segunda conferência independente do ΣMsf. O mesmo FS divide c' e tan φ' do reaterro, do contato e do solo de fundação, até a carga da base igualar a capacidade "
            "de carga (EN 1997-1, anexo D), com o fator de Davis. O empuxo ativo age na vertical do pé de trás, com o atrito δ."
            + (" A terra da frente não entra nesta conta." if geo["tem_frente"] else ""))
        d.eq("q<sub>u</sub> = c·N<sub>c</sub>·i<sub>c</sub>·b<sub>c</sub> + 0,5·γ·B'·N<sub>γ</sub>·i<sub>γ</sub>·b<sub>γ</sub>;  B' = B − 2|e|;  q<sub>u</sub>·B' = N")
        d.eq(f"FS = {br(fu['FS'])}: E = {br(fu['E'], 1)} kN/m; N = {br(fu['N'], 1)} kN/m; T = {br(fu['T'], 1)} kN/m; e = {br(fu['e'])} m; B' = {br(fu['Bl'])} m")
        d.eq(f"{html.escape(fu['solo'])}, já reduzido: c = {br(fu['c'])} kPa; φ = {br(fu['phi'], 1)}°; N<sub>c</sub> = {br(fu['Nc'], 1)}; N<sub>γ</sub> = {br(fu['Ng'], 1)}; "
             f"i<sub>c</sub> = {br(fu['ic'])}; i<sub>γ</sub> = {br(fu['ig'])}; b<sub>c</sub> = {br(fu['bc'])}; b<sub>γ</sub> = {br(fu['bg'])}")
        d.eq(f"q<sub>u</sub> = {br(fu['c'])}·{br(fu['Nc'], 1)}·{br(fu['ic'])}·{br(fu['bc'])} + 0,5·{br(fu['gamma'], 1)}·{br(fu['Bl'])}·{br(fu['Ng'], 1)}·{br(fu['ig'])}·{br(fu['bg'])} = "
             f"{br(fu['qu'], 1)} kPa;  N/B' = {br(fu['N'] / fu['Bl'], 1)} kPa")
        if fu["FS"] < p["FS_global"]:
            d.p(f"<b>Este FS é menor que o ΣMsf mínimo de {br(p['FS_global'])}: o solo sob a base pode romper.</b> O que mais aumenta a resistência é alargar o primeiro bloco para a frente do muro.")
    ju = plano.juntas(c, geo)
    if ju:
        d.h2("Deslizamento nas juntas com a resistência reduzida")
        d.p("Terceira conferência independente do ΣMsf. O que está acima de cada junta escorrega sobre ela, com o mesmo FS dividindo as resistências do solo, das costas e da junta "
            "(fator de Davis com ψ = 0 na junta).")
        d.eq("FS = (N·tan φ<sub>j</sub>* + c<sub>j</sub>*·L)/T")
        d.tab("Juntas com a resistência reduzida", ["Junta", "E (kN/m)", "N (kN/m)", "T (kN/m)", "FS"], [[j["junta"], br(j["E"], 1), br(j["N"], 1), br(j["T"], 1), br(j["FS"])] for j in ju])
        pj = min(ju, key=lambda j: j["FS"])
        if pj["FS"] < p["FS_global"]:
            d.p(f"<b>A junta {pj['junta']} tem FS menor que o ΣMsf mínimo de {br(p['FS_global'])}: a parte de cima do muro pode escorregar.</b> O que mais ajuda é alargar os blocos acima dela.")
    ta = plano.talude(c, geo)
    if ta:
        d.h2("Talude atrás do muro")
        d.p("Deslizamento raso do trecho mais íngreme do terreno, sem contar a coesão. Este FS não depende do muro.")
        d.eq(f"FS = tan φ'/tan β = tan {br(ta['phi'], 1)}°/tan {br(ta['beta'], 1)}° = {br(ta['FS'])}")
        if ta["FS"] < p["FS_global"] and not ta["coesao"]:
            d.p(f"<b>Este FS é menor que o ΣMsf mínimo de {br(p['FS_global'])}: nenhum muro resolve; o talude precisa ser mais suave.</b>")
    d.h2("Cálculo analítico de apoio")
    d.p("Equilíbrio limite com o empuxo ativo de Coulomb no dorso retilíneo, para comparar com o PLAXIS. Não substitui os resultados acima.")
    d.tab("Quadro do cálculo analítico", ["Verificação", "Calculado", "Exigido", "Situação"], [[a, b_, e, _sit(s)] for a, b_, e, s in MA.quadro(r)])
    d.fig("Forças na base pelo cálculo analítico (tracejado: dorso de cálculo)", D.secao(c, r), prog)
    d.h2("Limites desta memória")
    d.p("Todo o solo atrás do muro sobe como reaterro, com as camadas informadas; um corte provisório no terreno natural não é modelado. Não estão incluídos: pressão de água, "
        "sismo, adensamento e fluência. O tombamento não tem FS próprio: é representado pela excentricidade na base e pelo ΣMsf. Os deslocamentos dependem dos módulos E' informados. "
        "O resultado também depende da malha: repita o cálculo com uma malha mais fina antes de concluir.")
    d("<h2>Referências</h2><p>ASSOCIAÇÃO BRASILEIRA DE NORMAS TÉCNICAS. <b>NBR 11682</b>: estabilidade de encostas. Rio de Janeiro, 2009.</p>"
      "<p>BATHURST, R. J.; RAJAGOPAL, K. Large-scale triaxial compression testing of geocell-reinforced granular soils. <b>Geotechnical Testing Journal</b>, v. 16, n. 3, p. 296-303, 1993.</p>"
      "<p>BERGADO, D. T. et al. The interaction mechanism and behavior of hexagonal wire mesh reinforced embankment with silty sand backfill on soft clay. <b>Computers and Geotechnics</b>, v. 30, p. 517-534, 2003.</p>"
      "<p>BOLTON, M. D. The strength and dilatancy of sands. <b>Géotechnique</b>, v. 36, n. 1, p. 65-78, 1986.</p>"
      "<p>DAVIS, E. H. Theories of plasticity and the failure of soil masses. In: LEE, I. K. (ed.). <b>Soil mechanics</b>: selected topics. London: Butterworths, 1968. p. 341-380.</p>"
      "<p>EUROPEAN COMMITTEE FOR STANDARDIZATION. <b>EN 1997-1</b>: Eurocode 7: geotechnical design: part 1: general rules. Brussels, 2004. Annex D.</p>"
      "<p>GRODECKI, M. Gabion retaining wall stability: a case study. <b>Technical Transactions</b>, n. 2025/016, 2025. Disponível em: https://doi.org/10.37705/TechTrans/e2025016.</p>"
      "<p>BENTLEY SYSTEMS. <b>PLAXIS 2D</b>: Reference Manual; Material Models Manual.</p></body></html>")
    return "".join(d.o)


def _desl(d, s, c):
    k = s["desl"]
    d.eq(f"FS<sub>desl</sub> = [N·tan φ + c·(d − 2e)]/(μ·H) = [{br(s['N'])}·tan {br(s['phi'], 1)}° + {br(s['c'], 1)}·{br(max(s['d'] - 2 * max(s['e'], 0), 0))}]/"
         f"({br(c['mu'])}·{br(s['H'])}) = {br(k['FS'])} {'≥' if k['ok'] else '&lt;'} {br(k['req'])} ({ok(k['ok'])})")
