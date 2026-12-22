"""GEO5 Gabion: leva o caso, calcula e lê o relatório.

1. Sheeting Check: File > Import > GEO5 XML (modelo.py) e Edit > Copy data;
2. Gabion: Edit > Paste data into new project (solos, perfil, sobrecarga, configuração Brasil);
3. na tela: Settings (pressão mínima), Material, Geometry (α e os blocos, do 1 para cima), Foundation, Terrain,
   Stage settings (dorso do muro);
4. Verification, Bearing cap. (R ou "Do not calculate") e Dimensioning, uma análise por junta entre blocos;
5. File > Print document em texto; o programa confere que o relatório é do caso.
"""
from __future__ import annotations

import re
import time
from pathlib import Path

from . import driver as G
from . import trava
from .modelo import gerar_xml

G.MODULOS.setdefault("gabion", ("Gabion_5_EN.exe", ".gga"))
INPUT = {"Settings": 2, "Material": 3, "Geometry": 4, "Foundation": 8, "Terrain": 9, "Stage settings": 15}
ANALYSIS = {"Verification": 1, "Bearing cap.": 2, "Dimensioning": 3}


class Tela:
    def __init__(self, g):
        self.g = g
        self.sub = None

    # ---------------------------------------------------------- quadros e controles
    def quadro(self, nome):
        menu, k = ("%i", INPUT[nome]) if nome in INPUT else ("%a", ANALYSIS[nome])
        if not self.g._menu([menu], self.g._popup_aberto):
            raise G.ErroGeo5(f"O menu do quadro {nome} não abriu")
        self.g.main.type_keys("{DOWN}" * k + "{ENTER}", set_foreground=True)
        time.sleep(1.2)
        self.erro()
        subs = [c for c in self.g.main.descendants() if c.class_name().startswith("TSubForm") and c.is_visible()]
        self.nome_sub = [c.window_text() for c in subs]
        self.sub = next((c for c in subs if c.window_text().strip().lower().startswith(nome.lower()[:7])), None)
        if self.sub is None:
            raise G.ErroGeo5(f"O quadro {nome} do Gabion não abriu (aberto: {self.nome_sub})")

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
        txt = f"{v:.2f}".replace(".", ",") if isinstance(v, (int, float)) else G._escapar(str(v))
        campo.click()
        campo.type_keys("^a{BACKSPACE}" + txt + "{TAB}", set_foreground=True, with_spaces=True)
        time.sleep(0.2)
        self.erro()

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
            self.g._responder(m, ("OK",))
            raise G.ErroGeo5(f"O GEO5 recusou um dado: {txt[:300]}")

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

    def geometria(self, c):
        self.quadro("Geometry")
        grid = self.ctrl("TEnvSelectionGrid")[0]
        grid.set_focus()
        grid.send_keystrokes("^a")
        time.sleep(0.5)
        grid.send_keystrokes("{DELETE}")
        time.sleep(1)
        q = self.g._visivel("TMsgBox")
        if q is not None and not self.g._responder(q, ("Yes",)):
            raise G.ErroGeo5("O Gabion não deixou apagar os blocos do projeto novo")
        time.sleep(0.8)
        for b in c["blocos"]:
            self.botao("Add").click()
            d = self.dialogo("TGE_Dlg_1_Blok")
            self.lista(0, b["material"], d)        # a lista começa com "(not assigned)"
            f = self.campos(d)
            self.digitar(f[0], b["b"])
            self.digitar(f[1], b["h"])
            if len(f) > 2:                         # o bloco 1 não tem deslocamento
                self.digitar(f[2], b["a"])
            self.confirmar(d, "TGE_Dlg_1_Blok")
        self.digitar(self.campos()[0], c["inclinacao"])

    def resto(self, c):
        if c["contato"]["modo"] == "informado":
            self.quadro("Foundation")
            self.lista(0, 1)                       # input parameters of contact base-soil
            self.lista(1, 0)                       # input angle of friction base-soil
            f = self.campos()
            self.digitar(f[0], c["contato"]["psi"])
            self.digitar(f[1], c["contato"]["a"])
        if c["terreno"]["terreno_tipo"] != "horizontal":
            import math
            self.quadro("Terrain")
            bs = [b for b in self.ctrl("TEnvButton") if not b.window_text()]
            y = min(b.rectangle().top for b in bs)
            sorted([b for b in bs if b.rectangle().top - y < 12], key=lambda b: b.rectangle().left)[1].click()
            time.sleep(1)
            self.digitar(self.campos()[1], 1 / math.tan(math.radians(c["beta"])))     # Slope 1:s
        self.quadro("Stage settings")
        self.lista(1, 1 if c["dorso"] == "reto" else 0)
