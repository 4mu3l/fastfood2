(function () {
  "use strict";
  const { api, brl, el, icone, toast, desenharIcones, abrirModal, fecharModal } = window.Sabor;
  const raiz = document.getElementById("novo-pedido");
  const $ = (id) => document.getElementById(id);
  const urls = raiz.dataset;
  const FORMAS = JSON.parse($("formas-pagamento").textContent);

  const estado = {
    catalogo: { categorias: [], produtos: [], combos: [] },
    aba: "todos", itens: [], cliente: null, pagamentos: [], total: 0, proximoId: 1, calculo: 0,
  };
  let temporizador = null;
  let ultimaConsulta = 0;

  const valorRadio = (nome) => document.querySelector(`input[name="${nome}"]:checked`)?.value || "";

  /* Cabeçalho do pedido */
  function aplicarRegras() {
    const tipo = valorRadio("tipo_atendimento");
    const local = document.querySelector('input[name="modalidade"][value="local"]');
    local.disabled = tipo !== "balcao";
    if (local.disabled && local.checked) {
      document.querySelector('input[name="modalidade"][value="retirada"]').checked = true;
    }
    const modalidade = valorRadio("modalidade");
    $("bloco-mesa").hidden = modalidade !== "local";
    $("bloco-entrega").hidden = modalidade !== "delivery";
    $("cliente-obrigatorio").hidden = !(modalidade === "delivery" || tipo === "aplicativo");
    agendarCalculo();
  }

  function mostrarCliente() {
    const cliente = estado.cliente;
    $("cliente-busca-area").hidden = Boolean(cliente);
    $("cliente-escolhido").hidden = !cliente;
    const seletor = $("endereco");
    seletor.replaceChildren(el("option", { value: "", text: cliente ? "Selecione o endereço" : "Selecione o cliente primeiro" }));
    if (cliente) {
      $("cliente-nome").textContent = `${cliente.nome} · ${cliente.telefone}`;
      for (const endereco of cliente.enderecos) {
        seletor.append(el("option", { value: endereco.id, text: endereco.texto, selected: endereco.principal }));
      }
    }
    $("sem-endereco").hidden = !cliente || cliente.enderecos.length > 0;
    agendarCalculo();
  }

  async function buscarClientes() {
    const termo = $("cliente-busca").value.trim();
    const consulta = ++ultimaConsulta;
    const lista = $("cliente-resultados");
    if (termo.length < 2) {
      lista.hidden = true;
      return;
    }
    try {
      const { clientes } = await api(`${urls.urlClientes}?q=${encodeURIComponent(termo)}`);
      if (consulta !== ultimaConsulta) return;
      lista.replaceChildren(...(clientes.length ? clientes.map((c) => el("button", {
        type: "button",
        onclick: () => { estado.cliente = c; lista.hidden = true; $("cliente-busca").value = ""; mostrarCliente(); },
      }, [el("strong", { text: c.nome }), el("small", { text: c.telefone })])) : [
        el("button", { type: "button", disabled: true, text: "Nenhum cliente encontrado" }),
      ]));
      lista.hidden = false;
    } catch (erro) {
      toast(erro.message, "error");
    }
  }

  async function salvarClienteRapido(evento) {
    evento.preventDefault();
    const formulario = evento.target;
    const dados = Object.fromEntries(new FormData(formulario));
    const endereco = {};
    for (const campo of ["logradouro", "numero", "complemento", "bairro", "cidade", "uf", "cep"]) {
      endereco[campo] = dados[campo];
      delete dados[campo];
    }
    if (endereco.logradouro) dados.endereco = endereco;
    delete dados.csrfmiddlewaretoken;
    const botao = formulario.querySelector("button[type=submit]");
    botao.disabled = true;
    try {
      const { cliente } = await api(urls.urlClienteRapido, { metodo: "POST", dados });
      estado.cliente = cliente;
      mostrarCliente();
      fecharModal($("modal-cliente"));
      formulario.reset();
      toast("Cliente cadastrado.", "success");
    } catch (erro) {
      toast(erro.message, "error");
    } finally {
      botao.disabled = false;
    }
  }

  /* Catálogo */
  function desenharAbas() {
    const abas = [
      { id: "todos", nome: "Todos" }, { id: "combos", nome: "Combos" },
      ...estado.catalogo.categorias.map((c) => ({ id: String(c.id), nome: c.nome })),
    ];
    $("abas").replaceChildren(...abas.map((aba) => el("button", {
      type: "button", class: estado.aba === aba.id ? "ativo" : "", text: aba.nome,
      onclick: () => { estado.aba = aba.id; desenharAbas(); desenharCatalogo(); },
    })));
  }

  function cartaoProduto(produto, tipo) {
    const emPromocao = tipo === "produto" && produto.promocao;
    return el("button", {
      type: "button", class: "produto-cartao", onclick: () => abrirItem(produto, tipo),
    }, [
      el("span", { class: "produto-imagem" }, produto.imagem
        ? el("img", { src: produto.imagem, alt: "", loading: "lazy" })
        : icone(tipo === "combo" ? "package" : "sandwich")),
      el("strong", { text: produto.nome }),
      emPromocao ? el("span", { class: "promo", text: produto.promocao }) : null,
      tipo === "combo" ? el("small", { class: "item-extra", text: produto.itens.join(" + ") }) : null,
      el("span", { class: "preco" }, [
        emPromocao ? el("s", { text: brl(produto.preco_base) }) : null, brl(produto.preco),
      ]),
    ]);
  }

  function desenharCatalogo() {
    const termo = $("busca-produto").value.trim().toLowerCase();
    const confere = (item) => !termo || item.nome.toLowerCase().includes(termo);
    const { produtos, combos } = estado.catalogo;
    let cartoes = [];
    if (estado.aba === "todos" || estado.aba === "combos") {
      cartoes = combos.filter(confere).map((c) => cartaoProduto(c, "combo"));
    }
    if (estado.aba !== "combos") {
      cartoes = cartoes.concat(
        produtos.filter((p) => confere(p) && (estado.aba === "todos" || String(p.categoria) === estado.aba))
          .map((p) => cartaoProduto(p, "produto")),
      );
    }
    $("catalogo").replaceChildren(...(cartoes.length ? cartoes : [
      el("div", { class: "vazio", style: "grid-column:1/-1" }, [icone("search-x"), el("strong", { text: "Nenhum item encontrado" })]),
    ]));
    desenharIcones();
  }

  /* Modal de item */
  let rascunho = null;

  function precoRascunho() {
    let unitario = Number(rascunho.origem.preco);
    for (const opcao of Object.values(rascunho.variacoes)) unitario += Number(opcao.ajuste);
    for (const { adicional, quantidade } of rascunho.adicionais.values()) unitario += Number(adicional.preco) * quantidade;
    return unitario;
  }

  function atualizarPrecoModal() {
    $("item-preco").textContent = brl(precoRascunho() * rascunho.quantidade);
    $("item-quantidade").textContent = rascunho.quantidade;
  }

  function sinal(valor) {
    const numero = Number(valor);
    if (!numero) return "";
    return `${numero > 0 ? "+" : "−"} ${brl(Math.abs(numero))}`;
  }

  function abrirItem(origem, tipo) {
    rascunho = { origem, tipo, quantidade: 1, variacoes: {}, adicionais: new Map() };
    $("item-titulo").textContent = origem.nome;
    $("item-descricao").textContent = tipo === "combo" ? origem.itens.join(" + ") : origem.descricao;
    $("item-observacao").value = "";
    const blocos = [];
    for (const grupo of origem.grupos || []) {
      if (grupo.obrigatorio) rascunho.variacoes[grupo.id] = grupo.opcoes[0];
      blocos.push(el("div", { class: "grupo-opcoes" }, [
        el("span", { class: "rotulo", text: `${grupo.nome}${grupo.obrigatorio ? " (obrigatório)" : ""}` }),
        el("div", { class: "opcoes-seg" }, grupo.opcoes.map((opcao, indice) => el("label", {}, [
          el("input", {
            type: "radio", name: `grupo-${grupo.id}`, checked: grupo.obrigatorio && indice === 0,
            onchange: () => { rascunho.variacoes[grupo.id] = opcao; atualizarPrecoModal(); },
          }),
          el("span", {}, [opcao.nome, sinal(opcao.ajuste) ? el("small", { class: "preco-extra", text: sinal(opcao.ajuste) }) : null]),
        ]))),
      ]));
    }
    if (origem.adicionais?.length) {
      blocos.push(el("div", { class: "grupo-opcoes" }, [
        el("span", { class: "rotulo", text: "Adicionais" }),
        ...origem.adicionais.map((adicional) => el("div", { class: "linha-adicional" }, [
          el("label", {}, [
            el("input", {
              type: "checkbox", class: "check",
              onchange: (e) => {
                if (e.target.checked) rascunho.adicionais.set(adicional.id, { adicional, quantidade: 1 });
                else rascunho.adicionais.delete(adicional.id);
                atualizarPrecoModal();
              },
            }),
            adicional.nome,
          ]),
          el("span", { class: "num", text: `+ ${brl(adicional.preco)}` }),
        ])),
      ]));
    }
    $("item-opcoes").replaceChildren(...blocos);
    atualizarPrecoModal();
    abrirModal($("modal-item"));
  }

  function confirmarItem() {
    const { origem, tipo, quantidade, variacoes, adicionais } = rascunho;
    const escolhidas = Object.values(variacoes);
    const extras = [...escolhidas.map((v) => v.nome), ...[...adicionais.values()].map((a) => `+ ${a.adicional.nome}`)];
    estado.itens.push({
      chave: estado.proximoId++, nome: origem.nome, tipo, id: origem.id, quantidade, unitario: precoRascunho(), extras,
      variacoes: escolhidas.map((v) => v.id),
      adicionais: [...adicionais.values()].map((a) => ({ id: a.adicional.id, quantidade: a.quantidade })),
      observacao: $("item-observacao").value.trim(),
    });
    fecharModal($("modal-item"));
    desenharComanda();
    agendarCalculo();
  }

  /* Comanda */
  function desenharComanda() {
    $("comanda-vazia").hidden = estado.itens.length > 0;
    $("comanda-contagem").textContent = estado.itens.reduce((t, i) => t + i.quantidade, 0);
    $("comanda-itens").replaceChildren(...estado.itens.map((item) => el("div", { class: "comanda-item" }, [
      el("header", {}, [el("span", { text: item.nome }), el("span", { class: "num", text: brl(item.unitario * item.quantidade) })]),
      item.extras.length ? el("span", { class: "item-extra", text: item.extras.join(" · ") }) : null,
      item.observacao ? el("span", { class: "item-obs", text: item.observacao }) : null,
      el("footer", {}, [
        el("span", { class: "passo" }, [
          el("button", { type: "button", "aria-label": "Diminuir", onclick: () => alterarQuantidade(item, -1) }, icone("minus")),
          el("span", { text: item.quantidade }),
          el("button", { type: "button", "aria-label": "Aumentar", onclick: () => alterarQuantidade(item, 1) }, icone("plus")),
        ]),
        el("button", {
          type: "button", class: "icone-botao perigo", "aria-label": `Remover ${item.nome}`,
          onclick: () => { estado.itens = estado.itens.filter((i) => i !== item); desenharComanda(); agendarCalculo(); },
        }, icone("trash-2")),
      ]),
    ])));
    desenharIcones();
  }

  function alterarQuantidade(item, delta) {
    item.quantidade = Math.min(99, item.quantidade + delta);
    if (item.quantidade < 1) estado.itens = estado.itens.filter((i) => i !== item);
    desenharComanda();
    agendarCalculo();
  }

  function montarDados() {
    const modalidade = valorRadio("modalidade");
    return {
      tipo_atendimento: valorRadio("tipo_atendimento"), modalidade,
      cliente: estado.cliente?.id || null,
      mesa: modalidade === "local" ? $("mesa").value : null,
      atendente: $("atendente").value,
      observacoes: $("observacoes").value,
      cupom: $("cupom").value.trim(),
      entrega: modalidade === "delivery" ? {
        endereco: $("endereco").value, distancia_km: $("distancia").value,
        taxa: $("taxa").value, entregador: $("entregador").value,
      } : null,
      itens: estado.itens.map((i) => ({
        produto: i.tipo === "produto" ? i.id : null, combo: i.tipo === "combo" ? i.id : null,
        quantidade: i.quantidade, variacoes: i.variacoes, adicionais: i.adicionais, observacao: i.observacao,
      })),
      pagamentos: estado.pagamentos.filter((p) => p.valor).map(({ forma, valor }) => ({ forma, valor })),
    };
  }

  function mostrarErros(lista) {
    $("erros").hidden = !lista.length;
    $("erros").replaceChildren(...lista.map((m) => el("p", { text: m })));
  }

  function agendarCalculo() {
    clearTimeout(temporizador);
    temporizador = setTimeout(calcular, 220);
  }

  function mostrarTotais(resumo) {
    $("subtotal").textContent = brl(resumo.subtotal);
    $("desconto").textContent = `− ${brl(resumo.desconto)}`;
    $("taxa-total").textContent = brl(resumo.taxa_entrega);
    $("total").textContent = brl(resumo.total);
    $("linha-desconto").hidden = !Number(resumo.desconto);
    $("linha-taxa").hidden = valorRadio("modalidade") !== "delivery";
    estado.total = Number(resumo.total);
    atualizarRestante();
  }

  async function calcular() {
    if (!estado.itens.length) {
      mostrarErros([]);
      mostrarTotais({ subtotal: 0, desconto: 0, taxa_entrega: 0, total: 0 });
      return;
    }
    const requisicao = ++estado.calculo;
    try {
      const resumo = await api(urls.urlCalcular, { metodo: "POST", dados: montarDados() });
      if (requisicao !== estado.calculo) return;
      mostrarErros([]);
      mostrarTotais(resumo);
    } catch (erro) {
      if (requisicao === estado.calculo) mostrarErros(erro.lista?.length ? erro.lista : [erro.message]);
    }
  }

  /* Pagamentos */
  const pago = () => estado.pagamentos.reduce((t, p) => t + (Number(p.valor) || 0), 0);

  function atualizarRestante() {
    const falta = Math.round((estado.total - pago()) * 100) / 100;
    const texto = $("pagamento-restante");
    texto.textContent = falta >= 0 ? `Restante: ${brl(falta)}` : `Excede em ${brl(-falta)}`;
    texto.classList.toggle("erro-texto", falta < 0);
  }

  function desenharPagamentos() {
    $("pagamentos").replaceChildren(...estado.pagamentos.map((pagamento) => el("div", { class: "linha-pagamento" }, [
      el("select", {
        class: "input select", "aria-label": "Forma de pagamento",
        onchange: (e) => { pagamento.forma = e.target.value; },
      }, FORMAS.map(([valor, rotulo]) => el("option", { value: valor, text: rotulo, selected: valor === pagamento.forma }))),
      el("input", {
        class: "input", type: "number", min: "0.01", step: "0.01", placeholder: "0,00", "aria-label": "Valor",
        value: pagamento.valor, oninput: (e) => { pagamento.valor = e.target.value; atualizarRestante(); },
      }),
      el("button", {
        type: "button", class: "icone-botao perigo", "aria-label": "Remover pagamento",
        onclick: () => { estado.pagamentos = estado.pagamentos.filter((p) => p !== pagamento); desenharPagamentos(); },
      }, icone("x")),
    ])));
    desenharIcones();
    atualizarRestante();
  }

  async function registrar() {
    const botao = $("registrar");
    botao.disabled = true;
    botao.textContent = "Registrando…";
    mostrarErros([]);
    try {
      const { url } = await api(urls.urlCriar, { metodo: "POST", dados: montarDados() });
      window.location.href = url;
    } catch (erro) {
      mostrarErros(erro.lista?.length ? erro.lista : [erro.message]);
      toast("O pedido não foi registrado. Revise os avisos.", "error");
      botao.disabled = false;
      botao.textContent = "Registrar pedido";
    }
  }

  async function iniciar() {
    document.querySelectorAll('input[name="tipo_atendimento"], input[name="modalidade"]').forEach((c) => {
      c.addEventListener("change", aplicarRegras);
    });
    $("busca-produto").addEventListener("input", desenharCatalogo);
    $("cliente-busca").addEventListener("input", buscarClientes);
    $("cliente-trocar").addEventListener("click", () => { estado.cliente = null; mostrarCliente(); });
    $("form-cliente").addEventListener("submit", salvarClienteRapido);
    $("item-menos").addEventListener("click", () => { rascunho.quantidade = Math.max(1, rascunho.quantidade - 1); atualizarPrecoModal(); });
    $("item-mais").addEventListener("click", () => { rascunho.quantidade = Math.min(99, rascunho.quantidade + 1); atualizarPrecoModal(); });
    $("item-confirmar").addEventListener("click", confirmarItem);
    $("aplicar-cupom").addEventListener("click", calcular);
    $("taxa").addEventListener("input", agendarCalculo);
    $("adicionar-pagamento").addEventListener("click", () => {
      const falta = Math.max(0, Math.round((estado.total - pago()) * 100) / 100);
      estado.pagamentos.push({ forma: FORMAS[3]?.[0] || FORMAS[0][0], valor: falta ? falta.toFixed(2) : "" });
      desenharPagamentos();
    });
    $("distancia").addEventListener("change", async () => {
      const distancia = $("distancia").value;
      if (!distancia) return agendarCalculo();
      try {
        const { taxa } = await api(`${urls.urlTaxa}?distancia=${encodeURIComponent(distancia)}`);
        $("taxa").value = taxa;
      } catch (erro) {
        $("taxa").value = "";
        toast(erro.message, "warning");
      }
      agendarCalculo();
    });
    $("registrar").addEventListener("click", registrar);
    aplicarRegras();
    mostrarCliente();
    try {
      estado.catalogo = await api(urls.urlCatalogo);
      desenharAbas();
      desenharCatalogo();
    } catch (erro) {
      $("catalogo").replaceChildren(el("div", { class: "vazio", style: "grid-column:1/-1", text: erro.message }));
    }
  }

  iniciar();
})();
