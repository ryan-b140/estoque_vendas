const raiz = document.getElementById("app");
const dlg = document.getElementById("dlg");

let status = {};
let eu = null;
let aba = "vender";
let periodo = "hoje";
let carrinho = [];
let desconto = "";
let pagamento = "";

const reais = c => (c / 100).toLocaleString("pt-BR", { style: "currency", currency: "BRL" });
const dataBr = s => `${s.slice(8, 10)}/${s.slice(5, 7)}/${s.slice(0, 4)} ${s.slice(11, 16)}`;
const iso = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

function h(tag, attrs = {}, ...filhos) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === false || v === undefined) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k === "class") el.className = v;
    else el.setAttribute(k, v === true ? "" : v);
  }
  for (const f of filhos.flat()) {
    if (f !== null && f !== false && f !== undefined) el.append(f);
  }
  return el;
}

async function api(caminho, corpo) {
  const opcoes = corpo === undefined ? {} : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(corpo),
  };
  const r = await fetch(caminho, opcoes);
  const dados = await r.json().catch(() => ({}));
  if (!r.ok) {
    const e = new Error(dados.erro || "Erro inesperado.");
    e.status = r.status;
    e.codigo = dados.codigo;
    throw e;
  }
  return dados;
}

let timerAviso;
function aviso(texto, erro = false) {
  const el = document.getElementById("aviso");
  el.textContent = texto;
  el.className = erro ? "erro-aviso" : "";
  el.style.display = "block";
  clearTimeout(timerAviso);
  timerAviso = setTimeout(() => (el.style.display = "none"), 4500);
}

async function tratarErro(e) {
  if (e.status === 401) {
    eu = null;
    status = await api("/api/status").catch(() => ({ pagamentos: [] }));
    telaLogin();
  } else if (e.codigo === "trocar_senha") {
    telaTroca(true);
  } else {
    aviso(e.message, true);
  }
}

function janela(titulo, ...conteudo) {
  dlg.replaceChildren(
    h("h2", {}, titulo), ...conteudo,
    h("div", { class: "botoes" }, h("button", { class: "pri", onclick: () => dlg.close() }, "Fechar")),
  );
  dlg.showModal();
}

function formulario(titulo, campos, textoBotao, enviar) {
  const erro = h("p", { class: "erro" });
  const entradas = campos.map(c => c.opcoes
    ? h("select", {}, c.opcoes.map(o => h("option", { value: o.valor }, o.rotulo)))
    : h("input", { type: c.tipo || "text", value: c.valor ?? "", placeholder: c.dica || "", autocomplete: "off" }));
  const form = h("form", {
    onsubmit: async ev => {
      ev.preventDefault();
      const valores = {};
      campos.forEach((c, i) => (valores[c.nome] = entradas[i].value));
      try {
        await enviar(valores);
        dlg.close();
      } catch (e) {
        if (e.status === 401 || e.codigo) { dlg.close(); tratarErro(e); } else erro.textContent = e.message;
      }
    },
  },
    h("h2", {}, titulo),
    campos.map((c, i) => h("label", {}, c.rotulo, entradas[i])),
    erro,
    h("div", { class: "botoes" },
      h("button", { type: "button", onclick: () => dlg.close() }, "Cancelar"),
      h("button", { class: "pri" }, textoBotao)),
  );
  dlg.replaceChildren(form);
  dlg.showModal();
  entradas[0].focus();
}

function telaLogin() {
  const erro = h("p", { class: "erro" });
  const login = h("input", { autocomplete: "username" });
  const senha = h("input", { type: "password", autocomplete: "current-password" });
  raiz.replaceChildren(h("div", { class: "cartao-login" },
    h("h1", {}, "Estoque e Vendas"),
    status.dica_login && h("div", { class: "dica" },
      h("b", {}, "Primeiro acesso? "), "Entre com o usuário ", h("b", {}, "admin"),
      " e a senha ", h("b", {}, "admin123"), ". Em seguida o sistema vai pedir que você crie uma senha nova."),
    h("form", {
      onsubmit: async ev => {
        ev.preventDefault();
        try {
          eu = await api("/api/login", { login: login.value, senha: senha.value });
          aba = "vender";
          eu.trocar_senha ? telaTroca(true) : telaPrincipal();
        } catch (e) {
          erro.textContent = e.message;
          senha.value = "";
        }
      },
    },
      h("label", {}, "Usuário", login),
      h("label", {}, "Senha", senha),
      erro,
      h("button", { class: "pri" }, "Entrar")),
  ));
  login.focus();
}

async function enviarTroca(v) {
  if (v.nova !== v.confirmar) throw new Error("A confirmação não é igual à nova senha.");
  await api("/api/trocar-senha", { atual: v.atual, nova: v.nova });
  eu.trocar_senha = false;
  aviso("Senha alterada com sucesso.");
}

const camposTroca = [
  { nome: "atual", rotulo: "Senha atual", tipo: "password" },
  { nome: "nova", rotulo: "Nova senha (mínimo 6 caracteres)", tipo: "password" },
  { nome: "confirmar", rotulo: "Repita a nova senha", tipo: "password" },
];

function telaTroca(obrigatoria) {
  const erro = h("p", { class: "erro" });
  const campos = camposTroca.map(c => h("input", { type: "password", autocomplete: "off" }));
  raiz.replaceChildren(h("div", { class: "cartao-login" },
    h("h1", {}, "Crie sua senha"),
    h("p", {}, "Por segurança, troque a senha provisória por uma só sua."),
    h("form", {
      onsubmit: async ev => {
        ev.preventDefault();
        try {
          await enviarTroca({ atual: campos[0].value, nova: campos[1].value, confirmar: campos[2].value });
          telaPrincipal();
        } catch (e) {
          erro.textContent = e.message;
        }
      },
    },
      camposTroca.map((c, i) => h("label", {}, c.rotulo, campos[i])),
      erro,
      h("button", { class: "pri" }, "Salvar senha"),
      h("div", { class: "botoes" }, h("button", { type: "button", onclick: sair }, "Sair"))),
  ));
  campos[0].focus();
}

async function sair() {
  await api("/api/logout", {}).catch(() => {});
  eu = null;
  carrinho = []; desconto = ""; pagamento = "";
  status = await api("/api/status");
  telaLogin();
}

async function telaPrincipal() {
  const admin = eu.perfil === "admin";
  const abas = [["vender", "Vender", false], ["produtos", "Produtos", false],
                ["relatorios", "Relatórios", true], ["usuarios", "Usuários", true]]
    .filter(a => admin || !a[2]);
  const conteudo = h("main");
  raiz.replaceChildren(
    h("header", { class: "topo" },
      h("h1", {}, "Estoque e Vendas"),
      h("div", {},
        h("span", {}, `${eu.nome} (${admin ? "administrador" : "vendedor"})`),
        h("button", { class: "mini", onclick: () => formulario("Trocar senha", camposTroca, "Salvar", enviarTroca) }, "Trocar senha"),
        " ", h("button", { class: "mini", onclick: sair }, "Sair"))),
    h("nav", { class: "abas" }, abas.map(([id, nome]) =>
      h("button", { class: id === aba ? "ativa" : "", onclick: () => { aba = id; telaPrincipal(); } }, nome))),
    conteudo,
  );
  const desenho = { vender: abaVender, produtos: abaProdutos, relatorios: abaRelatorios, usuarios: abaUsuarios };
  try {
    await desenho[aba](conteudo);
  } catch (e) {
    tratarErro(e);
  }
}

async function abaVender(div) {
  const produtos = await api("/api/produtos");
  carrinho = carrinho.flatMap(i => {
    const p = produtos.find(p => p.id === i.id);
    return p && p.quantidade > 0
      ? [{ ...i, nome: p.nome, preco: p.preco, max: p.quantidade, qtd: Math.min(i.qtd, p.quantidade) }] : [];
  });
  const busca = h("input", { type: "search", "aria-label": "Buscar produto", placeholder: "Buscar produto (Enter adiciona)" });
  const lista = h("div", { class: "lista" });
  const corpoCarrinho = h("div");
  const lblSub = h("div");
  const lblDesc = h("div");
  const lblTotal = h("div", { class: "total" });
  const erro = h("p", { class: "erro" });
  const campoDesc = h("input", { type: "text", inputmode: "decimal", value: desconto, placeholder: "0", oninput: () => { desconto = campoDesc.value; totais(); } });
  const botoesPag = status.pagamentos.map(p => h("button", { type: "button", "aria-pressed": String(p === pagamento),
    onclick: () => { pagamento = p; botoesPag.forEach(b => b.setAttribute("aria-pressed", String(b.textContent === p))); } }, p));
  const finalizar = h("button", { class: "ok", onclick: concluir }, "Finalizar venda");

  div.append(h("div", { class: "vender" },
    h("div", {}, h("h2", {}, "Produtos"), busca, lista),
    h("div", { class: "carrinho" }, h("h2", {}, "Venda atual"), corpoCarrinho, lblSub,
      h("label", {}, "Desconto (%)", campoDesc), lblDesc, lblTotal,
      h("h3", {}, "Forma de pagamento"), h("div", { class: "pagamentos" }, botoesPag), erro, finalizar),
  ));
  busca.addEventListener("input", desenharLista);
  busca.addEventListener("keydown", ev => {
    const termo = busca.value.trim().toLowerCase();
    if (ev.key !== "Enter" || !termo) return;
    const p = produtos.find(p => p.quantidade > 0 && p.nome.toLowerCase().includes(termo));
    if (p) { adicionar(p); busca.value = ""; desenharLista(); }
  });

  function desenharLista() {
    const termo = busca.value.trim().toLowerCase();
    const achados = produtos.filter(p => p.nome.toLowerCase().includes(termo));
    lista.replaceChildren(...(achados.length ? achados.map(p =>
      h("button", { class: "produto" + (p.quantidade === 0 ? " zerado" : ""), disabled: p.quantidade === 0, onclick: () => adicionar(p) },
        h("span", {}, p.nome, h("small", {}, p.quantidade === 0 ? "Sem estoque" : `Em estoque: ${p.quantidade}`)),
        h("b", {}, reais(p.preco))))
      : [h("p", { class: "vazio" }, produtos.length ? "Nenhum produto encontrado."
          : "Nenhum produto cadastrado ainda. Peça a um administrador para cadastrar na aba Produtos.")]));
  }

  function adicionar(p) {
    const item = carrinho.find(i => i.id === p.id);
    if ((item ? item.qtd : 0) + 1 > p.quantidade) return aviso(`Só há ${p.quantidade} em estoque de ${p.nome}.`, true);
    if (item) item.qtd++;
    else carrinho.push({ id: p.id, nome: p.nome, preco: p.preco, qtd: 1, max: p.quantidade });
    desenharCarrinho();
  }

  function mudar(item, delta) {
    const nova = item.qtd + delta;
    if (nova > item.max) return aviso(`Só há ${item.max} em estoque de ${item.nome}.`, true);
    if (nova <= 0) carrinho = carrinho.filter(i => i !== item);
    else item.qtd = nova;
    desenharCarrinho();
  }

  function desenharCarrinho() {
    corpoCarrinho.replaceChildren(carrinho.length
      ? h("table", {}, h("tbody", {}, carrinho.map(i => h("tr", {},
          h("td", {}, i.nome),
          h("td", {}, h("button", { class: "mini", onclick: () => mudar(i, -1) }, "−"), ` ${i.qtd} `,
            h("button", { class: "mini", onclick: () => mudar(i, 1) }, "+")),
          h("td", { class: "num" }, reais(i.preco * i.qtd)),
          h("td", {}, h("button", { class: "mini", title: "Remover", onclick: () => mudar(i, -i.qtd) }, "✕"))))))
      : h("p", { class: "vazio" }, "Clique em um produto para colocá-lo na venda."));
    totais();
  }

  function totais() {
    const sub = carrinho.reduce((s, i) => s + i.preco * i.qtd, 0);
    const pct = desconto.trim() === "" ? 0 : Number(desconto.replace(",", "."));
    const pctOk = Number.isFinite(pct) && pct >= 0 && pct <= 100;
    const valorDesc = pctOk ? Math.round(sub * pct / 100) : 0;
    lblSub.textContent = "Subtotal: " + reais(sub);
    lblDesc.textContent = pctOk ? "Desconto: -" + reais(valorDesc) : "Desconto inválido (use de 0 a 100).";
    lblTotal.textContent = "Total: " + reais(sub - valorDesc);
    finalizar.disabled = !carrinho.length || !pctOk;
  }

  async function concluir() {
    erro.textContent = "";
    finalizar.disabled = true;
    try {
      const venda = await api("/api/vendas", {
        itens: carrinho.map(i => ({ produto_id: i.id, quantidade: i.qtd })), desconto, pagamento,
      });
      carrinho = []; desconto = ""; pagamento = "";
      comprovante(venda);
      telaPrincipal();
    } catch (e) {
      if (e.status === 401 || e.codigo) tratarErro(e); else erro.textContent = e.message;
      totais();
    }
  }

  desenharLista();
  desenharCarrinho();
}

function comprovante(v) {
  janela(`Venda #${v.id} concluída`,
    h("table", {}, h("tbody", {}, v.itens.map(i => h("tr", {},
      h("td", {}, `${i.quantidade}× ${i.nome}`), h("td", { class: "num" }, reais(i.total)))))),
    h("p", {}, `Subtotal: ${reais(v.subtotal)} · Desconto: ${reais(v.desconto)}`),
    h("p", { class: "total" }, reais(v.total)),
    h("p", {}, `Pagamento: ${v.pagamento}`),
    h("p", { class: "vazio" }, "Comprovante de controle interno, sem valor fiscal."),
  );
}

async function abaProdutos(div) {
  const produtos = await api("/api/produtos");
  const admin = eu.perfil === "admin";
  const recarregar = () => telaPrincipal();

  const novo = () => formulario("Novo produto", [
    { nome: "nome", rotulo: "Nome do produto" },
    { nome: "preco", rotulo: "Preço de venda (R$)", dica: "Ex.: 12,50" },
    { nome: "quantidade", rotulo: "Quantidade em estoque", valor: "0" },
    { nome: "minimo", rotulo: "Avisar quando o estoque chegar a", valor: "5" },
  ], "Cadastrar", async v => { await api("/api/produtos", v); aviso("Produto cadastrado."); recarregar(); });

  const editar = p => formulario(`Editar: ${p.nome}`, [
    { nome: "nome", rotulo: "Nome do produto", valor: p.nome },
    { nome: "preco", rotulo: "Preço de venda (R$)", valor: (p.preco / 100).toFixed(2).replace(".", ",") },
    { nome: "minimo", rotulo: "Avisar quando o estoque chegar a", valor: p.minimo },
  ], "Salvar", async v => { await api("/api/produtos/editar", { id: p.id, ...v }); aviso("Produto atualizado."); recarregar(); });

  const repor = p => formulario(`Repor estoque: ${p.nome}`, [
    { nome: "quantidade", rotulo: `Quantas unidades chegaram? (hoje: ${p.quantidade})` },
  ], "Adicionar ao estoque", async v => { await api("/api/produtos/repor", { id: p.id, ...v }); aviso("Estoque atualizado."); recarregar(); });

  div.append(
    h("div", { class: "barra" }, h("h2", { style: "margin:0" }, "Produtos"),
      admin && h("button", { class: "pri", onclick: novo }, "+ Novo produto")),
    produtos.length ? h("table", {},
      h("thead", {}, h("tr", {}, h("th", {}, "Produto"), h("th", { class: "num" }, "Preço"),
        h("th", { class: "num" }, "Estoque"), admin && h("th", {}, ""))),
      h("tbody", {}, produtos.map(p => {
        const baixo = p.quantidade <= p.minimo;
        return h("tr", { class: baixo ? "baixo" : "" },
          h("td", {}, p.nome, baixo && h("span", { class: "etiqueta" }, p.quantidade === 0 ? "Sem estoque" : "Estoque baixo")),
          h("td", { class: "num" }, reais(p.preco)),
          h("td", { class: "num" }, p.quantidade),
          admin && h("td", {}, h("button", { class: "mini", onclick: () => editar(p) }, "Editar"), " ",
            h("button", { class: "mini", onclick: () => repor(p) }, "Repor estoque")));
      })))
      : h("p", { class: "vazio" }, admin ? "Nenhum produto ainda. Clique em “+ Novo produto” para começar." : "Nenhum produto cadastrado."),
  );
}

function intervalo(tipo) {
  const hoje = new Date();
  if (tipo === "hoje") return [iso(hoje), iso(hoje)];
  if (tipo === "7") { const d = new Date(); d.setDate(d.getDate() - 6); return [iso(d), iso(hoje)]; }
  if (tipo === "mes") return [iso(new Date(hoje.getFullYear(), hoje.getMonth(), 1)), iso(hoje)];
  return ["", ""];
}

async function abaRelatorios(div) {
  const [ini, fim] = intervalo(periodo);
  const q = `?inicio=${ini}&fim=${fim}`;
  const [rel, vendas] = await Promise.all([api("/api/relatorio" + q), api("/api/vendas" + q)]);

  const sel = h("select", { onchange: () => { periodo = sel.value; telaPrincipal(); } },
    [["hoje", "Hoje"], ["7", "Últimos 7 dias"], ["mes", "Este mês"], ["tudo", "Todo o período"]]
      .map(([v, n]) => h("option", { value: v }, n)));
  sel.value = periodo;

  const card = (titulo, valor) => h("div", { class: "card" }, titulo, h("b", {}, valor));
  const tabela = (cabecalho, linhas) => h("table", {}, h("thead", {}, h("tr", {}, cabecalho.map(c => h("th", {}, c)))), h("tbody", {}, linhas));

  const cancelar = v => formulario(`Cancelar venda #${v.id}`, [
    { nome: "motivo", rotulo: "Motivo do cancelamento" },
  ], "Cancelar venda", async f => {
    await api("/api/vendas/cancelar", { id: v.id, motivo: f.motivo });
    aviso("Venda cancelada e estoque devolvido.");
    telaPrincipal();
  });

  div.append(
    h("div", { class: "barra" }, h("h2", { style: "margin:0" }, "Relatórios"), sel),
    h("div", { class: "cards" },
      card("Faturamento", reais(rel.faturamento)), card("Vendas concluídas", rel.qtd_vendas),
      card("Ticket médio", reais(rel.ticket_medio)), card("Descontos dados", reais(rel.descontos)),
      card("Vendas canceladas", rel.canceladas), card("Valor em estoque (hoje)", reais(rel.valor_estoque))),
    h("h3", {}, "Por forma de pagamento"),
    Object.keys(rel.por_pagamento).length
      ? tabela(["Forma", "Total"], Object.entries(rel.por_pagamento).map(([k, v]) => h("tr", {}, h("td", {}, k), h("td", {}, reais(v)))))
      : h("p", { class: "vazio" }, "Sem vendas no período."),
    h("h3", { style: "margin-top:1.2rem" }, "Produtos mais vendidos"),
    rel.mais_vendidos.length
      ? tabela(["Produto", "Unidades", "Total"], rel.mais_vendidos.map(r => h("tr", {}, h("td", {}, r.nome), h("td", {}, r.quantidade), h("td", {}, reais(r.total)))))
      : h("p", { class: "vazio" }, "Sem vendas no período."),
    h("h3", { style: "margin-top:1.2rem" }, "Estoque baixo"),
    rel.estoque_baixo.length
      ? tabela(["Produto", "Em estoque", "Mínimo"], rel.estoque_baixo.map(p => h("tr", {}, h("td", {}, p.nome), h("td", {}, p.quantidade), h("td", {}, p.minimo))))
      : h("p", { class: "vazio" }, "Nenhum produto com estoque baixo."),
    h("h3", { style: "margin-top:1.2rem" }, "Vendas do período"),
    vendas.length ? vendas.map(v => h("details", { class: "venda" },
      h("summary", {}, `#${v.id} · ${dataBr(v.data)} · ${v.vendedor} · ${v.pagamento} · ${reais(v.total)} `,
        v.status === "cancelada" && h("span", { class: "cancelada" }, "cancelada")),
      h("p", {}, v.itens.map(i => `${i.quantidade}× ${i.nome} (${reais(i.total)})`).join(", ")),
      v.desconto > 0 && h("p", {}, `Desconto: ${reais(v.desconto)}`),
      v.status === "cancelada"
        ? h("p", {}, `Motivo: ${v.motivo} (por ${v.cancelada_por})`)
        : h("button", { class: "perigo mini", onclick: () => cancelar(v) }, "Cancelar venda")))
      : h("p", { class: "vazio" }, "Nenhuma venda no período."),
  );
}

async function abaUsuarios(div) {
  const usuarios = await api("/api/usuarios");

  const novo = () => formulario("Novo usuário", [
    { nome: "login", rotulo: "Usuário para entrar (sem espaços)" },
    { nome: "nome", rotulo: "Nome da pessoa" },
    { nome: "perfil", rotulo: "Perfil", opcoes: [
      { valor: "vendedor", rotulo: "Vendedor (vende e consulta produtos)" },
      { valor: "admin", rotulo: "Administrador (acesso total)" }] },
    { nome: "senha", rotulo: "Senha provisória (mínimo 6 caracteres)" },
  ], "Criar usuário", async v => {
    await api("/api/usuarios", v);
    aviso("Usuário criado. A pessoa vai criar uma senha própria no primeiro acesso.");
    telaPrincipal();
  });

  async function redefinir(u) {
    if (!confirm(`Gerar uma nova senha provisória para ${u.nome}?`)) return;
    try {
      const r = await api("/api/usuarios/redefinir", { login: u.login });
      janela("Senha provisória gerada",
        h("p", {}, `Passe esta senha para ${u.nome}. Ela será trocada no próximo acesso:`),
        h("p", { class: "total" }, r.senha_provisoria));
    } catch (e) { tratarErro(e); }
  }

  div.append(
    h("div", { class: "barra" }, h("h2", { style: "margin:0" }, "Usuários"), h("button", { class: "pri", onclick: novo }, "+ Novo usuário")),
    h("table", {},
      h("thead", {}, h("tr", {}, ["Usuário", "Nome", "Perfil", ""].map(c => h("th", {}, c)))),
      h("tbody", {}, usuarios.map(u => h("tr", {},
        h("td", {}, u.login), h("td", {}, u.nome), h("td", {}, u.perfil === "admin" ? "Administrador" : "Vendedor"),
        h("td", {}, h("button", { class: "mini", onclick: () => redefinir(u) }, "Redefinir senha")))))),
  );
}

(async function iniciar() {
  try {
    status = await api("/api/status");
  } catch {
    raiz.textContent = "Não consegui falar com o sistema. Confira se a janela do servidor continua aberta.";
    return;
  }
  try {
    eu = await api("/api/eu");
    eu.trocar_senha ? telaTroca(true) : telaPrincipal();
  } catch {
    telaLogin();
  }
})();
