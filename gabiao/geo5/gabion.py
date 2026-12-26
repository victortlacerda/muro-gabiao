"""GEO5 Gabion: leva o caso, calcula e lê o relatório.

1. Sheeting Check: File > Import > GEO5 XML (modelo.py) e Edit > Copy data;
2. Gabion: Edit > Paste data into new project (solos, perfil, sobrecarga, configuração Brasil);
3. na tela: Settings (pressão mínima), Material, Geometry (α e os blocos, do 1 para cima), Foundation, Terrain,
   Stage settings (dorso do muro);
4. Verification, Bearing cap. (R ou "Do not calculate") e Dimensioning, uma análise por junta entre blocos;
5. File > Print document em texto; o programa confere que o relatório é do caso.
"""
from __future__ import annotations

import math
import re
import time
from pathlib import Path

from .. import terreno as T
from . import driver as G
from . import trava
from .modelo import gerar_xml

G.MODULOS.setdefault("gabion", ("Gabion_5_EN.exe", ".gga"))
INPUT = {"Settings": 2, "Material": 3, "Geometry": 4, "Foundation": 8, "Terrain": 9, "Stage settings": 15}
ANALYSIS = {"Verification": 1, "Bearing cap.": 2, "Dimensioning": 3}


class Tela:
    def __init__(self, g, destino=None):
        self.g, self.destino = g, destino
        self.sub = None

    # ---------------------------------------------------------- quadros e controles
    def quadro(self, nome):
        menu, k = ("%i", INPUT[nome]) if nome in INPUT else ("%a", ANALYSIS[nome])
        subs = []
        for _ in range(3):                         # a tecla se perde se o GEO5 ainda estiver fechando outra janela
            if not self.g._menu([menu], self.g._popup_aberto):
                raise G.ErroGeo5(f"O menu do quadro {nome} não abriu")
            self.g.main.type_keys("{DOWN}" * k + "{ENTER}", set_foreground=True)
            t0 = time.time()
            while time.time() - t0 < 5:
                time.sleep(0.4)
                self.erro()
                try:
                    subs = [c for c in self.g.main.descendants() if c.class_name().lower().startswith("tsubform") and c.is_visible()]
                    self.sub = next((c for c in subs if c.window_text().strip().lower().startswith(nome.lower()[:7])), None)
                except Exception:  # noqa: BLE001   um controle deixou de existir enquanto o GEO5 trocava de quadro
                    continue
                if self.sub is not None:
                    time.sleep(0.5)
                    return
        raise G.ErroGeo5(f"O quadro {nome} do Gabion não abriu (aberto: {[c.window_text() for c in subs]})")

    def ctrl(self, classe, em=None):
        cs = [c for c in (em or self.sub).descendants() if c.class_name() == classe and c.is_visible()]
        return sorted(cs, key=lambda c: (c.rectangle().top, c.rectangle().left))

    def campos(self, em=None):
        return [c for c in self.ctrl("TEnvTextInputControl", em) if c.is_enabled()]

    def botao(self, texto, em=None):
        for c in self.ctrl("TEnvButton", em):
            if c.window_text().replace("&", "").strip().startswith(texto):
                return c
        raise G.ErroGeo5(f"Botão '{texto}' não encontrado no Gabion")

    def lista(self, k, item, em=None):
        d = self.ctrl("TEnvDropDown", em)[k]
        d.set_focus()
        time.sleep(0.2)
        d.type_keys("{HOME}" + "{DOWN}" * item, set_foreground=False)
        time.sleep(0.6)

    def digitar(self, campo, v):
        txt = f"{v:.2f}".replace(".", ",") if isinstance(v, (int, float)) else G._escapar(str(v)).replace(" ", "{SPACE}")
        for ultima in (False, True):               # uma tecla perdida faz o GEO5 recusar o campo: digita de novo uma vez
            campo.click()
            campo.type_keys("^a{BACKSPACE}" + txt + "{TAB}", set_foreground=True, with_spaces=True)
            time.sleep(0.2)
            try:
                return self.erro()
            except G.ErroGeo5:
                if ultima:
                    raise

    def dialogo(self, classe, espera=10):
        t0 = time.time()
        while time.time() - t0 < espera:
            w = self.g._visivel(classe)
            if w is not None:
                return w
            time.sleep(0.2)
        raise G.ErroGeo5(f"O quadro {classe} do Gabion não abriu")

    def confirmar(self, dlg, classe):
        self.botao("Add", dlg).click()
        time.sleep(0.8)
        self.erro()
        w = self.g._visivel(classe)
        if w is not None:                      # o quadro fica aberto para o próximo item
            self.botao("Cancel", w).click()
            time.sleep(0.5)

    def erro(self):
        m = self.g._visivel("TMsgBox")
        if m is not None:
            txt = " ".join(c.window_text() for c in m.descendants() if c.window_text()).strip()
            if self.destino:                       # o texto do aviso é desenhado, não é um controle: só a imagem mostra
                from .foto import foto
                foto(m.handle, str(self.destino / "geo5_mensagem.png"))
            self.g._responder(m, ("OK",))
            raise G.ErroGeo5(f"O GEO5 mostrou um aviso ({txt[:200]})" + (f". Imagem do aviso: {self.destino / 'geo5_mensagem.png'}" if self.destino else ""))

    # ---------------------------------------------------------- dados do caso
    def pressao_minima(self, k):
        self.quadro("Settings")
        cb = [c for c in self.ctrl("TEnvCheckBox") if "minimum pressure" in c.window_text()][0]
        ligado = bool(self.campos())
        if ligado != bool(k):
            cb.set_focus()
            cb.send_keystrokes(" ")
            time.sleep(0.8)
        if k:
            self.digitar(self.campos()[0], k)

    def materiais(self, c):
        self.quadro("Material")
        for m in c["materiais"]:
            self.botao("Add").click()
            d = self.dialogo("TGE_Dlg_1_Material")
            f = self.campos(d)
            if len(f) != 7:
                raise G.ErroGeo5(f"New material: esperava 7 campos e achei {len(f)}")
            for campo, v in zip(f, (m["nome"], m["gamma"], m["phi"], m["c"], m["Rt"], m["v"], m["Rs"])):
                self.digitar(campo, v)
            self.confirmar(d, "TGE_Dlg_1_Material")

    def marcar(self, linha):
        """Marca a linha da tabela (a primeira é 1) e devolve o botão "Edit No. n". Tem de ser o clique real do mouse: o
        clique por mensagem não marca nada. O clique alterna a seleção, por isso confere e clica de novo."""
        for _ in range(4):
            self.g.main.set_focus()
            self.ctrl("TEnvSelectionGrid")[0].click_input(coords=(100, 30 + 19 * linha))
            time.sleep(0.5)
            bs = [x for x in self.ctrl("TEnvButton") if x.window_text().replace("&", "").startswith("Edit No.")]
            if bs:
                return bs[0]
        raise G.ErroGeo5(f"Não consegui marcar a linha {linha} da tabela do Gabion")

    def apagar(self, n, linha=1):
        """Apaga n linhas da tabela do quadro aberto, sempre na mesma posição."""
        for _ in range(n):
            for _ in range(3):                     # com o computador carregado, a pergunta demora ou a tecla se perde
                self.marcar(linha)
                self.ctrl("TEnvSelectionGrid")[0].type_keys("{DELETE}", set_foreground=True)
                try:
                    q = self.dialogo("TMsgBox", 5)
                except G.ErroGeo5:
                    continue
                time.sleep(0.5)
                if self.g._responder(q, ("Yes",)):
                    break
            else:
                raise G.ErroGeo5("O Gabion não apagou as linhas que vêm no projeto novo")
            time.sleep(0.6)

    def _bloco(self, d, b):
        self.lista(0, b["material"], d)            # a lista começa com "(not assigned)"
        f = self.campos(d)
        self.digitar(f[0], b["b"])
        self.digitar(f[1], b["h"])
        if len(f) > 2:                             # o bloco 1 não tem deslocamento
            self.digitar(f[2], b["a"])

    def geometria(self, c, existentes=3):
        """O projeto novo traz 3 blocos e o GEO5 não deixa menos de 2: apaga o terceiro, edita os dois de baixo e
        acrescenta os outros."""
        classe = "TGE_Dlg_1_Blok"
        self.quadro("Geometry")
        self.apagar(existentes - 2)
        for i, linha in ((1, 2), (2, 1)):          # a tabela mostra o bloco de cima primeiro
            bt = self.marcar(linha)
            if bt.window_text().replace("&", "") != f"Edit No. {i}":
                raise G.ErroGeo5(f"Não consegui abrir o bloco {i} do Gabion")
            bt.click()
            d = self.dialogo(classe)
            self._bloco(d, c["blocos"][i - 1])
            next(x for x in self.ctrl("TEnvButton", d) if x.window_text().replace("&", "") == "OK").click()
            time.sleep(0.8)
            self.erro()
        for b in c["blocos"][2:]:
            self.botao("Add").click()
            d = self.dialogo(classe)
            self._bloco(d, b)
            self.confirmar(d, classe)
        self.digitar(self.campos()[0], c["inclinacao"])

    def resto(self, c):
        if c["contato"]["modo"] == "informado":
            self.quadro("Foundation")
            self.lista(0, 1)                       # input parameters of contact base-soil
            self.lista(1, 0)                       # input angle of friction base-soil
            f = self.campos()
            self.digitar(f[0], c["contato"]["psi"])
            self.digitar(f[1], c["contato"]["a"])
        self.terreno(c)
        self.quadro("Stage settings")
        self.lista(1, 1 if c["dorso"] == "reto" else 0)

    def terreno(self, c, existentes=0):
        """Quadro Terrain: figura 2 para o talude sem fim; nos outros, a figura geral com os pontos (z para baixo)."""
        rel, m = T.relativos(c["terreno"])
        if not rel and not m:
            return
        self.quadro("Terrain")
        bs = [b for b in self.ctrl("TEnvButton") if not b.window_text()]
        y = min(b.rectangle().top for b in bs)
        figuras = sorted([b for b in bs if b.rectangle().top - y < 12], key=lambda b: b.rectangle().left)
        figuras[10 if rel else 1].click()
        time.sleep(1)
        if not rel:
            self.digitar(self.campos()[1], 1 / m)  # Slope 1:s
            return
        if existentes:
            self.apagar(existentes, linha=2)
        classe = "TTLZ_Dlg_1ObecnyTeren"
        self.botao("Add").click()
        d = self.dialogo(classe)
        for x, y in rel:                           # o ponto (0; 0) já existe; o quadro fica aberto para o próximo
            f = self.campos(d)
            self.digitar(f[0], x)
            self.digitar(f[1], -y)
            self.botao("Add", d).click()
            time.sleep(0.6)
            self.erro()
        self.botao("Cancel", d).click()
        time.sleep(0.5)

    def capacidade(self, R):
        """Os campos só ficam ativos depois que existe uma análise em Verification."""
        self.quadro("Verification")
        self.quadro("Bearing cap.")
        if R is None:
            next(c for c in self.ctrl("TEnvRadioButton") if c.window_text() == "Do not calculate").click()
            time.sleep(0.8)
        else:
            self.digitar(self.campos()[0], R)      # Stress in the footing bottom já vem "rectangle"

    def juntas(self, n):
        """Uma análise de Dimensioning por junta, para as n juntas saírem no relatório."""
        import win32api
        import win32con
        import win32gui
        self.quadro("Dimensioning")
        for k in range(2, n + 1):
            r = self.ctrl("TGeoCalculationList")[0].rectangle()
            pt = (r.left - 44, r.top + 13)         # botão "+" da barra, desenhado à esquerda da lista de análises
            h = win32gui.WindowFromPoint(pt)
            p = win32api.MAKELONG(*win32gui.ScreenToClient(h, pt))
            win32gui.PostMessage(h, win32con.WM_LBUTTONDOWN, 1, p)
            win32gui.PostMessage(h, win32con.WM_LBUTTONUP, 0, p)
            time.sleep(1)
            self.digitar(self.campos()[0], str(k))


def rodar(c, destino, pasta_exe=None, log=print):
    """Leva o caso ao Gabion, calcula e devolve o relatório lido (com "fotos": [(título, arquivo)])."""
    destino = Path(destino)
    destino.mkdir(parents=True, exist_ok=True)
    xml = gerar_xml(c, destino / "perfil_entrada.xml")
    pasta = {"pasta": pasta_exe} if pasta_exe else {}
    fotos = []
    with trava.usar(log):
        sc = G.Geo5("sheeting_check", log=log, **pasta)
        try:
            sc.abrir()
            sc.importar_xml(xml)
            sc.copiar_dados()
        finally:
            sc.fechar()
        g = G.Geo5("gabion", log=log, **pasta)

        def foto(titulo, nome):
            from .foto import foto as tirar
            try:
                arq = destino / f"geo5_{nome}.png"
                im = tirar(g.main.handle)
                im.crop((8, 8, im.width - 8, im.height - 8)).save(arq)
                fotos.append((titulo, str(arq)))
            except Exception as e:  # noqa: BLE001
                log(f"  (imagem {nome} não saiu: {e})")
        try:
            g.abrir()
            g.colar_dados_novo()
            t = Tela(g, destino)
            log("Preenchendo o muro no Gabion")
            t.pressao_minima(c["k_min"])
            t.materiais(c)
            t.geometria(c)
            t.resto(c)
            try:
                t.capacidade(c["R"])
            except G.ErroGeo5 as e:                # "Design principles were not met! Correct the geometry input!"
                alto = [i + 1 for i, b in enumerate(c["blocos"]) if b["a"] > b["h"] + 1e-6]
                if not alto:
                    raise
                raise G.ErroGeo5(f"{e} O recuo a do bloco {', '.join(map(str, alto))} é maior que a altura da caixa, e o Gabion já recusou essa forma. "
                                 "Divida o degrau em mais fiadas, com recuo de no máximo a altura da caixa.") from e
            t.juntas(len(c["blocos"]) - 1)
            for titulo, quadro, nome in (("Geometria do muro (Geometry)", "Geometry", "geometria"),
                                         ("Terreno (Terrain)", "Terrain", "terreno"),
                                         ("Capacidade de carga (Bearing cap.)", "Bearing cap.", "base"),
                                         ("Juntas entre blocos (Dimensioning)", "Dimensioning", "juntas"),
                                         ("Verificação da base (Verification)", "Verification", "verificacao")):
                t.quadro(quadro)
                g.main.click_input(coords=(39, 267))   # botão de enquadrar o desenho inteiro
                time.sleep(0.6)
                foto(titulo, nome)
            g.salvar_como(destino / "gabion.gga")
            arq = g.exportar_relatorio(destino / "gabion_relatorio.txt")
        except Exception:
            foto("Erro", "erro")
            raise
        finally:
            g.fechar()
    r = ler_relatorio(G.ler_relatorio(arq))
    r["fotos"], r["relatorio"] = fotos, str(arq)
    conferir_entrada(c, r)
    return r


# ------------------------------------------------------------------ relatório
def _f(x):
    return float(x.strip().replace(",", "."))


def _v(rot, txt):
    m = re.search(rot + r"\s*=\s*(-?[\d.,]+)", txt)
    return _f(m.group(1)) if m else None


def _forcas(bloco):
    """Fh, z, Fv, x: x a partir da frente da base (ou da junta) e z negativo para cima."""
    out = []
    for ln in bloco.splitlines():
        c = ln.split("\t")
        if len(c) >= 6 and re.fullmatch(r"\s*-?[\d,.]+\s*", c[1]):
            out.append({"nome": c[0].strip(), "Fh": _f(c[1]), "y": -_f(c[2]), "Fv": _f(c[3]), "x": _f(c[4])})
    return out


def _externa(bloco):
    fs = [_f(x) for x in re.findall(r"Safety factor = ([\d.,]+)", bloco)] + [None, None]
    return {"forcas": _forcas(bloco), "Mres": _v("Mres", bloco), "Mtomb": _v("Movr", bloco), "Hres": _v("Hres", bloco),
            "H": _v("Hact", bloco), "FS_tomb": fs[0], "FS_desl": fs[1]}


def _linhas_tabela(txt, titulo, fim):
    a = txt.find("\n" + titulo)
    b = txt.find(fim, a)
    linhas = txt[a:b].splitlines() if a >= 0 and b > a else []
    return [[x.strip() for x in ln.split("\t")] for ln in linhas if ln.split("\t")[0].strip().isdigit()]


def ler_relatorio(txt, so_juntas=False):
    cortes = [(m.start(), m.group(1)) for m in re.finditer(
        r"\n(Verification No\.|Bearing capacity of foundation soil\n|Dimensioning No\.)", txt)]
    partes = {"Ver": [], "Bea": [], "Dim": []}
    for (i, nome), (f, _) in zip(cortes, cortes[1:] + [(len(txt), "")]):
        partes[nome[:3]].append(txt[i:f])
    if not partes["Dim"] or not (partes["Ver"] or so_juntas):
        raise G.ErroGeo5("O relatório do Gabion veio incompleto (faltam Verification ou Dimensioning)")
    r = {"externa": _externa((partes["Ver"] or [""])[0]), "juntas": {}, "fundacao": None}
    if partes["Bea"] and "not calculated" not in partes["Bea"][0]:
        b = partes["Bea"][0]
        r["fundacao"] = {"e_rel": _v(r"Max\. eccentricity of normal force\s+e", b),
                         "sigma": _v(r"Max\. stress at footing bottom\s+σ", b), "FS": _v("Safety factor", b)}
    for d in partes["Dim"]:
        m = re.search(r"joint above the block No\.:\s*(\d+)", d)
        if not m:
            continue
        fs = [_f(x) for x in re.findall(r"Safety factor = ([\d.,]+)", d)] + [None] * 4
        est = [_f(x) for x in re.findall(r"Computed stress-state\s*=\s*([\d.,]+)", d)] + [None, None]
        r["juntas"][int(m.group(1))] = {**_externa(d), "sigma": _v("Maximum pressure on the bottom block", d),
                                        "T": _v("Average value of pressure on face", d),
                                        "Qtr": _v("Shear force transferred by friction", d),
                                        "Fs": est[0], "Ft": est[1], "FS_pressao": fs[2], "FS_junta": fs[3]}
    r["blocos"] = [(int(x[0]), _f(x[1]), _f(x[2]), 0.0 if x[3] in ("-", "") else _f(x[3]), x[4])
                   for x in _linhas_tabela(txt, "Geometry of structure", "Gabion slope")][::-1]
    r["alfa"] = _v("Gabion slope", txt)
    r["solos"] = [x[1] for x in _linhas_tabela(txt, "Basic soil parameters", "\nSoil parameters")]
    r["terreno"] = txt[txt.find("\nTerrain profile"):txt.find("\nWater influence")].strip()
    r["criterios"] = {"tombamento": _v("SFo", txt), "deslizamento": _v("SFs", txt), "base": _v("SFb", txt),
                      "tela": _v("SFn", txt), "gamma_f": _v("γf", txt), "e_adm": _v("Allowable eccentricity :", txt)}
    m = re.search(r"Allowable eccentricity :\s*([\d.,]+)", txt)
    r["criterios"]["e_adm"] = _f(m.group(1)) if m else None
    return r


def conferir_entrada(c, r):
    """O relatório tem de ser do caso (se o Copy data falhar, o GEO5 cola o perfil anterior)."""
    if sorted(r["solos"]) != sorted(k["nome"] for k in c["camadas"]):
        raise G.ErroGeo5(f"O Gabion recebeu outros solos: {r['solos']}")
    if len(r["blocos"]) != len(c["blocos"]) or abs((r["alfa"] or 0) - c["inclinacao"]) > 0.0051:
        raise G.ErroGeo5(f"O Gabion ficou com outro muro: {r['blocos']}, α = {r['alfa']}")
    for (n, b, h, a, mat), q in zip(r["blocos"], c["blocos"]):
        if max(abs(b - q["b"]), abs(h - q["h"]), abs(a - q["a"])) > 0.0051 or mat != c["materiais"][q["material"] - 1]["nome"]:
            raise G.ErroGeo5(f"O bloco {n} do Gabion ficou diferente do caso: {(b, h, a, mat)}")
