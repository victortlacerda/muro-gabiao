// Programa do PLAXIS: completa o app.js com os campos do PLAXIS (caso.plaxis), o modelo previsto e a rodada.
"use strict";
let CAMPOS = [];
const doPlaxis = () => (caso.plaxis = caso.plaxis || {});
COL.blocos[0][1] = "largura b (m)"; COL.blocos[1][1] = "altura h (m)"; COL.blocos[2][1] = "recuo a (m)"; COL.blocos[3][1] = "material nº";
COL.camadas = [["nome", "Camada"], ["espessura", "espessura (m)"], ["gamma", "γunsat (kN/m³)"], ["gamma_sat", "γsat (kN/m³)"], ["phi", "φ' (°)"], ["c", "c'ref (kPa)"], ["psi", "ψ (°)"], ["delta", "δ (°)"], ["E", "E'ref (MPa)"], ["nu", "ν"]];

function montarCampos() {
  $("camposPlaxis").innerHTML = CAMPOS.map(([k, rot, un, , ajuda, ops]) => `<div class="campo-plaxis"><label>${esc(rot)}${un ? " (" + esc(un) + ")" : ""} ` +
    (ops ? `<select id="f_plaxis_${k}" data-p="${k}">${ops.map((o) => `<option>${esc(o)}</option>`).join("")}</select>` : `<input class="n" inputmode="decimal" id="f_plaxis_${k}" data-p="${k}">`) +
    `</label><p class="dica">${esc(ajuda)}</p></div>`).join("");
}
const preencherBase = preencher;
preencher = function (c) {
  c = structuredClone(c);
  c.plaxis = Object.assign(Object.fromEntries(CAMPOS.map((k) => [k[0], k[3]])), c.plaxis || {});
  preencherBase(c);
  document.querySelectorAll("[data-p]").forEach((e) => { e.value = txt(doPlaxis()[e.dataset.p]); });
};
document.addEventListener("input", (e) => {
  const k = e.target.dataset?.p;
  if (!k || !caso) return;
  doPlaxis()[k] = e.target.tagName === "SELECT" ? e.target.value : num(e.target.value);
  mudou();
}, true);

const apiBase = api;
api = async function (url, corpo) {
  if (url !== "/api/calcular") return apiBase(url, corpo);
  try {
    const r = await apiBase(url, corpo);
    $("modelo").innerHTML = r.modelo;
    $("calculados").innerHTML = "<table><tr><th>Valor</th><th>Resultado</th><th>De onde vem</th></tr>" + r.calculados.map((l) => `<tr>${l.map((x) => `<td>${esc(x)}</td>`).join("")}</tr>`).join("") + "</table>";
    return r;
  } catch (e) { $("modelo").innerHTML = $("calculados").innerHTML = ""; throw e; }
};
const conexao = () => Object.fromEntries(["porta", "senha", "exe", "python"].map((k) => [k, $("con_" + k).value]));
$("abrirPlaxis").onclick = async () => {
  try { await api("/api/abrir_plaxis", { conexao: conexao() }); $("saida").innerHTML = "<p>O PLAXIS está abrindo. Espere a janela dele aparecer antes de calcular.</p>"; }
  catch (e) { $("saida").innerHTML = `<p class="erro">${esc(e.message)}</p>`; }
};
rodar = async function (plaxis) {
  try {
    await api("/api/rodar", { caso, plaxis, conexao: conexao() });
    rodando = true; $("rodar").disabled = $("soMemoria").disabled = true; $("saida").innerHTML = ""; $("log").hidden = false; acompanhar();
  } catch (e) { $("saida").innerHTML = `<p class="erro">${esc(e.message)}</p>`; }
};
acompanhar = async function () {
  let s;
  try { s = await api("/api/estado"); } catch (e) { $("saida").innerHTML = '<p class="erro">O programa foi fechado. Abra o PROGRAMA_PLAXIS.bat de novo.</p>'; return; }
  $("log").textContent = s.log.join("\n") || "Iniciando…"; $("log").scrollTop = 1e9;
  if (s.rodando) { setTimeout(acompanhar, 1500); return; }
  rodando = false; $("rodar").disabled = $("soMemoria").disabled = false;
  if (s.erro) { $("saida").innerHTML = `<p class="erro">${esc(s.erro)}</p>`; return; }
  const r = s.resultado; if (!r) return;
  $("saida").innerHTML = `<p><a href="/memoria?pasta=${encodeURIComponent(r.pasta)}" target="_blank"><b>Abrir a memória de cálculo</b></a></p><p class="dica">Arquivos em ${esc(r.caminho)}</p>`
    + (r.quadro ? "<table><tr><th>Verificação</th><th>PLAXIS</th><th>Exigido</th><th></th></tr>" + r.quadro.map(([a, b, c, o]) => `<tr><td>${esc(a)}</td><td>${esc(b)}</td><td>${esc(c)}</td><td class="${o === null ? "" : o ? "ok" : "nok"}">${o === null ? "não verificada" : o ? "atende" : "não atende"}</td></tr>`).join("") + "</table>" : "")
    + r.avisos.map((a) => `<p class="aviso">${esc(a)}</p>`).join("");
};
(async () => {
  const p = await api("/api/plaxis");
  CAMPOS = p.campos; montarCampos();
  for (const [k, v] of Object.entries(p.conexao)) $("con_" + k).value = v;
  await iniciar();
})();
