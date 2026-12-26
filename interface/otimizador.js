// Otimizador: aba opcional. Cria a própria aba e os próprios campos; sem este arquivo, o programa funciona igual.
"use strict";
(async () => {
  const D = await api("/otimizador/campos"), muro = document.querySelector("main");
  const nav = document.createElement("nav"), tela = document.createElement("main");
  nav.className = "abas"; nav.innerHTML = '<button class="ativa" id="abaMuro">Muro</button><button id="abaOtim">Otimizador (opcional)</button>';
  tela.className = "uma"; tela.hidden = true;
  const br = (v, n = 2) => v == null ? "–" : Number(v).toLocaleString("pt-BR", { minimumFractionDigits: n, maximumFractionDigits: n }), pct = (v) => br(100 * v, 1) + "%";
  tela.innerHTML = `<section><h2>Otimizador <small>compara muros e mostra a folga de cada um; quem escolhe é você</small></h2>
<p class="dica">Monta muros com as medidas das faixas abaixo, para o mesmo solo, terreno, sobrecarga e critérios da aba Muro, e verifica cada um. Nada muda no seu muro até você clicar em "Usar este muro".</p>
<div class="rolar"><table><tr><th>Medida</th><th>mínimo</th><th>máximo</th><th>passo</th><th class="texto">O que é</th></tr>${D.faixas.map(([k, r, u, a]) => `<tr><td>${esc(r)} (${esc(u)})</td>${["min", "max", "passo"].map((x) =>
    `<td><input class="n" inputmode="decimal" data-o="${k}_${x}" aria-label="${esc(r)}, ${x}"></td>`).join("")}<td class="texto">${esc(a)}</td></tr>`).join("")}</table></div>
<p class="dica">${esc(D.porque)}</p><button id="oSugerir">Sugerir faixas pelo muro atual</button>
<div class="cartoes">${D.campos.map(([k, r, u, , a]) => `<div><label>${esc(r)}${u ? ` (${esc(u)})` : ""} <input class="n" inputmode="decimal" data-o="${k}"></label><p class="dica">${esc(a)}</p></div>`).join("")}</div>
<p><input type="checkbox" id="oReduzida"> <label class="lado" for="oReduzida">Verificar também a <b>ruptura do solo sob a base</b>, as juntas e o plano que corta os gabiões com a resistência reduzida</label></p>
<p class="dica">Um muro pode atender ao cálculo manual e ainda assim romper pelo solo sob a ponta da base. Desligado, a busca é rápida, mas não vê essa ruptura.</p>
<button id="oBuscar" class="principal">Comparar muros</button> <button id="oCancelar" hidden>Cancelar</button> <span id="oMsg" role="status"></span></section><div id="oSaida"></div>`;
  muro.before(nav); muro.after(tela);

  const campos = [...tela.querySelectorAll("[data-o]")], NOMES = { economica: "Econômica", equilibrada: "Equilibrada", conservadora: "Conservadora" };
  let sugestao = null, res = null, usado = null;
  const op = () => caso.otimizador || sugestao || {};
  function mostrar() { campos.forEach((e) => { e.value = txt(op()[e.dataset.o]); }); $("oReduzida").checked = !!op().resistencia_reduzida; }
  async function sugerir() { sugestao = await api("/otimizador/sugerir", { caso }); mostrar(); }
  function editar(k, v) { caso.otimizador = { ...op(), [k]: v }; }
  campos.forEach((e) => { e.oninput = () => editar(e.dataset.o, num(e.value)); });
  $("oReduzida").onchange = () => editar("resistencia_reduzida", $("oReduzida").checked);
  const erro = (e) => { $("oMsg").innerHTML = `<span class="erro">${esc(e.message)}</span>`; };
  $("oSugerir").onclick = async () => { delete caso.otimizador; $("oMsg").textContent = ""; try { await sugerir(); } catch (e) { erro(e); } };
  function abrir(o) {
    $("abaMuro").classList.toggle("ativa", !o); $("abaOtim").classList.toggle("ativa", o); muro.hidden = o; tela.hidden = !o;
    if (o) { if (caso.otimizador) mostrar(); else sugerir().catch(erro); }
  }
  $("abaMuro").onclick = () => abrir(false); $("abaOtim").onclick = () => abrir(true);

  const semOtim = () => JSON.stringify({ ...caso, otimizador: undefined, nome: "", obra: "" });
  $("oBuscar").onclick = async () => {
    try { caso.otimizador = { ...op() }; usado = semOtim(); await api("/otimizador/buscar", { caso }); $("oSaida").innerHTML = ""; acompanhar(); } catch (e) { erro(e); }
  };
  $("oCancelar").onclick = () => api("/otimizador/cancelar", {});
  async function acompanhar() {
    $("oBuscar").disabled = true; $("oCancelar").hidden = false;
    try {
      const s = await api("/otimizador/estado");
      if (s.rodando) { $("oMsg").textContent = s.total ? `${s.etapa}: ${s.feito} de ${s.total}` : "montando os muros…"; setTimeout(acompanhar, 700); return; }
      res = s.resultado; $("oMsg").textContent = res ? `Pronto em ${br(res.segundos, 0)} s.` : ""; if (res) resultado();
    } catch (e) { erro(e); }
    $("oBuscar").disabled = false; $("oCancelar").hidden = true;
  }
  const verif = (o) => "<table>" + o.itens.map((v) => { const n = v.nome.startsWith("Excentricidade") ? 3 : 2;
    return `<tr><td>${esc(v.nome)}</td><td>${v.valor > 99 ? "> 99" : br(v.valor, n)}</td><td>${n === 3 ? "≤" : "≥"} ${br(v.exigido, n)}</td><td class="${v.ok ? "ok" : "nok"}">${v.folga >= 9.99 ? "> 999%" : pct(v.folga)}</td></tr>`; }).join("") + "</table>";
  function cartao(titulo, por, o, n) {
    return `<div class="cartao"><h3>${titulo}</h3><p class="dica">${esc(por)}</p>${o.desenho}<p>Base ${br(o.medidas.B)} m, topo ${br(o.medidas.T)} m, avanço ${br(o.medidas.A)} m, caixa ${br(o.blocos[0].h)} m, α ${br(o.medidas.alfa, 1)}°</p>
<p><b>${br(o.volume)} m³/m</b> de gabião, ${br(o.tela, 1)} m²/m de tela${o.custo == null ? "" : `, R$ ${br(o.custo, 0)}/m`}</p>
${o.itens.length ? `<p>Folga: <b class="${o.ok ? "ok" : "nok"}">${pct(o.folga)}</b> (${esc(o.manda.toLowerCase())})</p><details><summary>Folga de cada verificação</summary>${verif(o)}</details>` : `<p class="nok">${esc(o.erro)}</p>`}
${n ? `<button data-usar="${n}">Usar este muro</button>` : ""}</div>`;
  }
  function resultado() {
    const r = res, d = r.destaque, cust = !!r.precos;
    const linha = (o, nome) => `<tr><td>${nome}</td><td>${br(o.blocos[0].h)}</td><td>${br(o.medidas.B)}</td><td>${br(o.medidas.T)}</td><td>${br(o.medidas.A)}</td><td>${br(o.medidas.alfa, 1)}</td><td>${br(o.volume)}</td><td>${br(o.tela, 1)}</td>${cust ? `<td>${br(o.custo, 0)}</td>` : ""}
<td class="${o.ok ? "ok" : "nok"}">${o.itens.length ? pct(o.folga) : "–"}</td><td>${o.ganho == null ? "–" : cust ? br(100000 * o.ganho, 1) + "%" : pct(o.ganho)}</td><td class="texto">${esc((o.manda || "não calculado").toLowerCase())}</td><td>${o.n ? `<button data-usar="${o.n}">Usar</button>` : ""}</td></tr>`;
    const tags = (n) => Object.keys(d).filter((k) => d[k] === n).map((k) => NOMES[k]).join(", ");
    $("oSaida").innerHTML = `<section><h2>Resultado</h2><p>${r.muros} muros diferentes; ${r.passam_manual} atendem ao cálculo manual e ${r.passam} atendem a tudo.
<a href="/otimizador/relatorio" target="_blank"><b>Abrir o relatório</b></a></p>${r.avisos.map((a) => `<p class="aviso">${esc(a)}</p>`).join("")}
<p class="cobre"><b>Verificado:</b> ${r.cobertura[0]}</p><p class="cobre"><b>Não verificado:</b> ${r.cobertura[1]}</p>
${Object.keys(r.reprovas).length ? `<details><summary>O que reprovou os outros muros</summary><table>${Object.entries(r.reprovas).sort((a, b) => b[1] - a[1]).map(([k, n]) => `<tr><td>${esc(k)}</td><td>${n}</td></tr>`).join("")}</table></details>` : ""}</section>
${r.opcoes.length ? `<section><h2>Três opções para comparar</h2><p class="dica">${esc(D.criterios.folga)}</p><div class="cartoes">${Object.entries(NOMES).filter(([k]) => d[k]).map(([k, n]) => cartao(n, D.criterios[k], r.opcoes[d[k] - 1], d[k])).join("")}
${cartao("Muro atual", "O da aba Muro, com as mesmas verificações.", r.atual, 0)}</div></section>
<section><h2>Consumo e folga</h2>${r.grafico}</section>
<section><h2>Todas as opções da linha</h2><p class="dica">Só entram os muros que nenhum outro supera ao mesmo tempo em consumo e em folga. Ganho: quanta folga cada ${cust ? "R$ 1.000" : "m³"} a mais compra, em relação à opção de cima.</p>
<div class="rolar"><table><tr><th>Opção</th><th>caixa (m)</th><th>base (m)</th><th>topo (m)</th><th>avanço (m)</th><th>α (°)</th><th>gabião (m³/m)</th><th>tela (m²/m)</th>${cust ? "<th>custo (R$/m)</th>" : ""}<th>folga</th><th>ganho</th><th class="texto">verificação mais apertada</th><th></th></tr>
${r.opcoes.map((o) => linha(o, `${o.n} ${tags(o.n)}`)).join("")}${linha(r.atual, "Muro atual")}</table></div></section>` : ""}`;
  }
  tela.addEventListener("click", (e) => {
    const b = e.target.closest("[data-usar]");
    if (!b) return;
    if (semOtim() !== usado) { $("oMsg").innerHTML = '<span class="erro">Os dados da aba Muro mudaram depois da comparação. Compare de novo antes de usar uma opção.</span>'; $("oMsg").scrollIntoView({ block: "center" }); return; }
    const o = res.opcoes[+b.dataset.usar - 1];
    preencher({ ...caso, blocos: o.blocos, inclinacao: o.medidas.alfa }); usado = semOtim(); abrir(false); scrollTo(0, 0);
  });
})();
