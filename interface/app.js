"use strict";
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const num = (v) => { const t = String(v ?? "").trim().replace(",", "."); return t === "" ? null : Number(t); };
const txt = (v) => (typeof v === "number" ? String(v).replace(".", ",") : v ?? "");
let caso = null, vista = { yaw: -38, pitch: 24 }, forma = null;

const COL = {
  blocos: [["b", "Width b (m)"], ["h", "Height h (m)"], ["a", "Offset a (m)"], ["material", "Material nº"]],
  materiais: [["nome", "Nome"], ["gamma", "γ (kN/m³)"], ["phi", "φ (°)"], ["c", "c (kPa)"], ["Rt", "Rt (kN/m)"], ["v", "v (m)"], ["Rs", "Rs (kN/m)"]],
  camadas: [["nome", "Camada"], ["espessura", "espessura (m)"], ["gamma", "γ (kN/m³)"], ["gamma_sat", "γsat (kN/m³)"], ["phi", "φ (°)"], ["c", "c (kPa)"], ["delta", "δ (°)"], ["E", "E (MPa)"], ["nu", "ν"]],
};
const TERRENO = { omega: "Inclinação ω (°)", h_omega: "Altura h (m)", terreno_a: "Trecho horizontal a (m)", berma_b: "Largura da berma b (m)", omega2: "Inclinação ω2 (°)", h_omega2: "Altura h2 (m)", terreno_pts: "Pontos: distância cota; distância cota" };
const USA = { "inclinado sem fim": ["omega"], "inclinado e horizontal": ["omega", "h_omega"], "horizontal, inclinado e horizontal": ["terreno_a", "omega", "h_omega"],
  "dois taludes com berma": ["omega", "h_omega", "berma_b", "omega2", "h_omega2"], "descendo e horizontal": ["omega", "h_omega"], "poligonal (pontos)": ["terreno_pts"] };
const FORMAS = { tras: "degraus atrás, frente reta", frente: "degraus na frente, costas retas", dois: "degraus dos dois lados", reto: "retangular", livre: "livre (tabela)" };

async function api(url, corpo) {
  const r = await fetch(url, corpo === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(corpo) });
  const d = await r.json();
  if (!r.ok || d.erro && url !== "/api/estado") throw new Error(d.erro || r.statusText);
  return d;
}

// ---------------------------------------------------------------- muro
function montarBlocos(f, H, h, B, T) {
  const n = Math.round(H / h);
  if (!(H > 0 && h > 0 && B > 0) || Math.abs(n * h - H) > 1e-6) throw new Error("A altura do muro tem de ser um múltiplo da altura do bloco.");
  if (f === "reto") T = B;
  if (!(T > 0) || T > B) throw new Error("A largura do topo tem de ser maior que zero e no máximo igual à da base.");
  const r2 = (v) => Math.round(v * 100) / 100, out = [];
  for (let i = 0; i < n; i++) {
    const b = r2(n > 1 ? B - (B - T) * i / (n - 1) : B), d = i ? r2(out[i - 1].b - b) : 0;
    out.push({ b, h, a: f === "frente" ? d : f === "dois" ? r2(d / 2) : 0, material: 1 });
  }
  return out;
}
function iconeMuro(f) {
  if (f === "livre") return '<svg width="54" height="40"><path d="M10 36V26H24V16H18V6H34V16H40V26H46V36Z" fill="none" stroke="#374151" stroke-dasharray="3 2"/></svg>';
  let s = "", x = 6;
  montarBlocos(f, 4, 1, 4, 1.6).forEach((b, i) => { x += b.a * 10; s += `<rect x="${x}" y="${29 - 9 * i}" width="${b.b * 10}" height="9" fill="#c4c8ce" stroke="#1f2937"/>`; });
  return `<svg width="54" height="40">${s}</svg>`;
}
function desenharFormas() {
  $("muros").innerHTML = Object.entries(FORMAS).map(([k, n]) => `<button class="muro${k === forma ? " ativa" : ""}" data-f="${k}">${iconeMuro(k)}<span>${n}</span></button>`).join("");
  $("gerador").hidden = forma === "livre";
  $("gT").parentElement.hidden = forma === "reto";
}
function adivinharForma() {
  const b = caso.blocos, H = b.reduce((s, x) => s + x.h, 0);
  $("gH").value = txt(Math.round(H * 100) / 100); $("gh").value = txt(b[0].h); $("gB").value = txt(b[0].b); $("gT").value = txt(b[b.length - 1].b);
  const d = b.slice(1).map((x, i) => [b[i].b - x.b, x.a]), t = (f) => d.every(f);
  forma = t(([w, a]) => !w && !a) ? "reto" : t(([, a]) => !a) ? "tras" : t(([w, a]) => Math.abs(w - a) < 0.011) ? "frente" : t(([w, a]) => Math.abs(w / 2 - a) < 0.011) ? "dois" : "livre";
}

// ---------------------------------------------------------------- formulário
function tabela(id) {
  const linhas = caso[id].map((l, i) => [l, i]);
  if (id === "blocos") linhas.reverse();
  $(id).innerHTML = "<tr>" + (id === "camadas" ? "" : "<th>Nº</th>") + COL[id].map((c) => `<th>${c[1]}</th>`).join("") + "<th></th></tr>" + linhas.map(([l, i]) =>
    "<tr>" + (id === "camadas" ? "" : `<td>${i + 1}</td>`) + COL[id].map(([k, n]) => `<td>${id === "blocos" && k === "a" && i === 0 ? "" :
      `<input class="${k === "nome" ? "t" : "n"}" ${k === "nome" ? "" : 'inputmode="decimal"'} id="f_${id}_${i}_${k}" aria-label="${esc(n)} ${i + 1}" data-tab="${id}" data-i="${i}" data-k="${k}" value="${esc(txt(l[k]))}">`}</td>`).join("")
    + `<td>${caso[id].length > 1 ? `<button data-tirar="${id}" data-i="${i}" aria-label="Remover linha ${i + 1}">×</button>` : ""}</td></tr>`).join("");
}
function camposTerreno() {
  $("camposTerreno").innerHTML = (USA[caso.terreno.terreno_tipo] || []).map((k) => `<label>${TERRENO[k]} <input class="${k === "terreno_pts" ? "t" : "n"}" ${k === "terreno_pts" ? 'placeholder="2 0; 6 2; 12 2"' : 'inputmode="decimal"'} id="f_terreno_${k}" data-t="${k}" value="${esc(txt(caso.terreno[k]))}"></label>`).join("");
}
function preencher(c) {
  caso = structuredClone(c);
  document.querySelectorAll("[data-c]").forEach((e) => { e.value = txt(caso[e.dataset.c]); });
  document.querySelectorAll("[data-fs]").forEach((e) => { e.value = txt(caso.FS[e.dataset.fs]); });
  ["blocos", "materiais", "camadas"].forEach(tabela);
  $("contato").value = caso.contato.modo; $("psi").value = txt(caso.contato.psi); $("ades").value = txt(caso.contato.a);
  $("camposContato").hidden = caso.contato.modo !== "informado";
  $("terreno").value = caso.terreno.terreno_tipo; $("terreno").dispatchEvent(new Event("change"));
  adivinharForma(); desenharFormas(); mudou();
}
let cotas = [];
new ResizeObserver(() => Cotas.sobrepor($("croqui"), cotas)).observe($("croqui"));  // janela ou coluna mudou de largura
let espera = null, pedido = 0;
function mudou() { clearTimeout(espera); espera = setTimeout(calcular, 250); }
async function calcular() {
  const n = ++pedido;
  try {
    const r = await api("/api/calcular", { caso });
    if (n !== pedido) return;
    $("msg").textContent = "";
    $("quadro").innerHTML = "<table><tr><th>Verificação</th><th>Calculado</th><th>Exigido</th><th></th></tr>" + r.quadro.map(([a, b, c, s]) =>
      `<tr><td>${a}</td><td>${b}</td><td>${c}</td><td class="${s === null ? "" : s ? "ok" : "nok"}">${s === null ? "não verificada" : s ? "atende" : "não atende"}</td></tr>`).join("") + "</table>" + (r.aviso ? `<p class="dica">${r.aviso}</p>` : "");
    cotas = r.cotas; Cotas.desenhar($("croqui"), r.croqui, cotas);
    $("secao").innerHTML = r.secao; $("diagrama").innerHTML = r.diagrama;
    $("rodar").disabled = $("soMemoria").disabled = rodando;
    girar();
  } catch (e) {
    if (n !== pedido) return;
    $("msg").textContent = e.message; $("quadro").innerHTML = ""; $("secao").innerHTML = ""; $("diagrama").innerHTML = "";
    $("rodar").disabled = $("soMemoria").disabled = true;
  }
}
let girando = false, denovo = false;
async function girar() {
  if (girando) { denovo = true; return; }
  girando = true;
  try { $("vista").innerHTML = (await api("/api/vista3d", { caso, ...vista })).svg; } catch (e) { /* o erro do caso já aparece no quadro */ }
  girando = false;
  if (denovo) { denovo = false; girar(); }
}

// ---------------------------------------------------------------- rodada
let rodando = false;
async function rodar(geo5) {
  try {
    await api("/api/rodar", { caso, geo5 });
    rodando = true; $("rodar").disabled = $("soMemoria").disabled = true; $("saida").innerHTML = ""; $("log").hidden = false; acompanhar();
  } catch (e) { $("msg").textContent = e.message; }
}
async function acompanhar() {
  const s = await api("/api/estado");
  $("log").textContent = s.log.join("\n") || "Iniciando…"; $("log").scrollTop = 1e9;
  if (s.rodando) { setTimeout(acompanhar, 1200); return; }
  rodando = false; $("rodar").disabled = $("soMemoria").disabled = false;
  if (s.erro) { $("saida").innerHTML = `<p class="erro">${esc(s.erro)}</p>`; return; }
  const r = s.resultado; if (!r) return;
  const f = (v, c) => v == null ? "–" : Number(v).toLocaleString("pt-BR", { minimumFractionDigits: c, maximumFractionDigits: c });
  $("saida").innerHTML = `<p><a href="/memoria?pasta=${encodeURIComponent(r.pasta)}" target="_blank"><b>Abrir a memória de cálculo</b></a></p><p class="dica">Arquivos em ${esc(r.caminho)}</p>`
    + (r.geo ? "<table><tr><th>Grandeza</th><th>Próprio</th><th>GEO5</th><th>Diferença</th></tr>" + r.geo.linhas.map((l) => `<tr><td>${esc(l.nome)}</td><td>${f(l.proprio, l.casas)}</td><td>${f(l.geo5, l.casas)}</td><td>${l.dif == null ? "–" : f(100 * l.dif, 1) + "%"}</td></tr>`).join("") + "</table>"
      + r.geo.avisos.map((a) => `<p class="aviso">${esc(a)}</p>`).join("") : "");
}

document.addEventListener("input", (e) => {
  const d = e.target.dataset, v = e.target.classList.contains("n") ? num(e.target.value) : e.target.value;
  if (!caso) return;
  if (d.c) caso[d.c] = v; else if (d.fs) caso.FS[d.fs] = v; else if (d.t && e.target.id !== "terreno") caso.terreno[d.t] = v;
  else if (d.tab) { caso[d.tab][d.i][d.k] = v; if (d.tab === "blocos") { forma = "livre"; desenharFormas(); } }
  else if (e.target.id === "psi") caso.contato.psi = v; else if (e.target.id === "ades") caso.contato.a = v; else return;
  mudou();
}, true);                                  // na captura: as cotas do desenho avisam o campo sem propagar
document.addEventListener("click", (e) => {
  const t = e.target.closest("[data-tirar]"), f = e.target.closest("[data-f]");
  if (t) {
    caso[t.dataset.tirar].splice(+t.dataset.i, 1);
    if (t.dataset.tirar === "blocos") { forma = "livre"; desenharFormas(); if (caso.blocos[0]) caso.blocos[0].a = 0; }
    tabela(t.dataset.tirar); mudou();
  }
  if (f) { forma = f.dataset.f; desenharFormas(); if (forma !== "livre") $("montar").click(); }
});
$("montar").onclick = () => {
  try {
    caso.blocos = montarBlocos(forma, ...["gH", "gh", "gB", "gT"].map((k) => num($(k).value)));
    $("erroMuro").textContent = ""; tabela("blocos"); mudou();
  } catch (e) { $("erroMuro").textContent = e.message; }
};
const mais = (bt, id) => { $(bt).onclick = () => {
  const l = structuredClone(caso[id][caso[id].length - 1]);
  if (id !== "blocos") l.nome = (id === "camadas" ? "Camada " : "Gabiao ") + (caso[id].length + 1); else { l.a = 0; forma = "livre"; desenharFormas(); }
  caso[id].push(l); tabela(id); mudou(); }; };
mais("maisBloco", "blocos"); mais("maisMaterial", "materiais"); mais("maisCamada", "camadas");
$("contato").onchange = () => { caso.contato.modo = $("contato").value; $("camposContato").hidden = caso.contato.modo !== "informado"; mudou(); };
$("rodar").onclick = () => rodar(true); $("soMemoria").onclick = () => rodar(false);
$("salvar").onclick = () => {
  const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([JSON.stringify(caso, null, 1)], { type: "application/json" }));
  a.download = (caso.nome || "muro").replace(/[^\p{L}\p{N}_-]+/gu, "_") + ".json"; a.click(); URL.revokeObjectURL(a.href);
};
$("abrir").onclick = () => $("arquivo").click();
$("arquivo").onchange = async () => { try { preencher(JSON.parse(await $("arquivo").files[0].text())); } catch (e) { $("msg").textContent = "Arquivo inválido: " + e.message; } $("arquivo").value = ""; };
let arr = null;
$("vista").onpointerdown = (e) => { arr = [e.clientX, e.clientY]; $("vista").setPointerCapture(e.pointerId); };
$("vista").onpointermove = (e) => { if (!arr) return;
  vista.yaw = Math.max(-80, Math.min(80, vista.yaw - (e.clientX - arr[0]) * 0.5)); vista.pitch = Math.max(3, Math.min(80, vista.pitch + (e.clientY - arr[1]) * 0.4));
  arr = [e.clientX, e.clientY]; girar(); };
$("vista").onpointerup = $("vista").onpointercancel = () => { arr = null; };
$("vista").ondblclick = () => { vista = { yaw: -38, pitch: 24 }; girar(); };

async function iniciar() {
  $("terreno").innerHTML = Object.values(Terrenos.TIPOS).map((t) => `<option>${t}</option>`).join("");
  $("terreno").addEventListener("change", () => { caso.terreno.terreno_tipo = $("terreno").value; camposTerreno(); mudou(); });
  Terrenos.seletor($("terreno"));
  const ex = await api("/api/exemplos");
  $("exemplos").innerHTML = ex.map((e, i) => `<option value="${i}">${esc(e.caso.nome)}</option>`).join("");
  $("exemplos").onchange = () => preencher(ex[$("exemplos").value].caso);
  preencher(ex[0].caso);
  if ((await api("/api/estado")).rodando) { rodando = true; $("log").hidden = false; acompanhar(); }
}
if (!document.getElementById("camposPlaxis")) iniciar();      // o programa do PLAXIS começa em plaxis.js
