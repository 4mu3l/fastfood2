(function () {
  "use strict";
  const { api, el, toast, desenharIcones, abrirModal, fecharModal } = window.Sabor;
  const quadro = document.getElementById("quadro");
  const urlStatus = (id) => quadro.dataset.urlStatus.replace("0", id);
  const MINUTOS_ALERTA = 30;
  const modalCancelar = document.getElementById("modal-cancelar");
  let carregando = false;
  let pedidoCancelando = null;

  function tempo(minutos) {
    if (minutos < 60) return `${minutos} min`;
    return `${Math.floor(minutos / 60)} h ${String(minutos % 60).padStart(2, "0")}`;
  }

  async function mudarStatus(pedido, acao, botao, observacao = "") {
    if (acao.status === "cancelado" && !observacao) {
      pedidoCancelando = pedido;
      modalCancelar.querySelector("[data-codigo]").textContent = pedido.codigo;
      modalCancelar.querySelector("textarea").value = "";
      abrirModal(modalCancelar);
      return;
    }
    botao.disabled = true;
    try {
      await api(urlStatus(pedido.id), { metodo: "POST", dados: { status: acao.status, observacao } });
      toast(`Pedido ${pedido.codigo} atualizado.`, "success");
      await atualizar();
    } catch (erro) {
      toast(erro.message, "error");
      botao.disabled = false;
    }
  }

  function cartao(pedido) {
    const itens = pedido.itens.map((item) => el("li", {}, [
      el("strong", { text: `${item.quantidade}× ${item.nome}` }),
      item.extras.length ? el("span", { class: "item-extra", text: item.extras.join(" · ") }) : null,
      item.observacao ? el("span", { class: "item-obs", text: item.observacao }) : null,
    ]));
    const acoes = pedido.acoes.map((acao) => {
      const cancelar = acao.status === "cancelado";
      const botao = el("button", {
        type: "button", class: `botao mini ${cancelar ? "perigo-leve" : "primario"}`, text: acao.rotulo,
        onclick: () => mudarStatus(pedido, acao, botao),
      });
      return botao;
    });
    return el("article", { class: `pedido-cartao ${pedido.minutos >= MINUTOS_ALERTA ? "atrasado" : ""}` }, [
      el("header", {}, [
        el("a", { href: pedido.url, text: pedido.codigo }),
        el("time", { text: tempo(pedido.minutos) }),
      ]),
      el("div", { class: "destino", text: `${pedido.modalidade} · ${pedido.destino}` }),
      pedido.entregador ? el("div", { class: "destino", text: `Entregador: ${pedido.entregador}` }) : null,
      el("ul", {}, itens),
      pedido.observacoes ? el("span", { class: "item-obs", text: pedido.observacoes }) : null,
      el("div", { class: "acoes" }, acoes),
    ]);
  }

  async function atualizar() {
    if (carregando) return;
    carregando = true;
    try {
      const { pedidos } = await api(quadro.dataset.urlQuadro);
      quadro.querySelectorAll("[data-coluna]").forEach((coluna) => {
        const lista = pedidos.filter((p) => p.status === coluna.dataset.coluna);
        coluna.querySelector(".contagem").textContent = lista.length;
        coluna.querySelector(".quadro-cartoes").replaceChildren(
          ...(lista.length ? lista.map(cartao) : [el("div", { class: "quadro-vazio", text: "Nenhum pedido" })]),
        );
      });
      document.getElementById("atualizado").textContent =
        `Atualizado às ${new Date().toLocaleTimeString("pt-BR", { hour: "2-digit", minute: "2-digit", second: "2-digit" })}`;
      desenharIcones();
    } catch (erro) {
      toast(erro.message, "error");
    } finally {
      carregando = false;
    }
  }

  modalCancelar.querySelector("[data-confirmar]").addEventListener("click", (evento) => {
    const motivo = modalCancelar.querySelector("textarea").value.trim();
    if (!motivo) {
      toast("Informe o motivo do cancelamento.", "warning");
      return;
    }
    const botao = evento.currentTarget;
    fecharModal(modalCancelar);
    mudarStatus(pedidoCancelando, { status: "cancelado" }, botao, motivo).finally(() => {
      botao.disabled = false;
    });
  });

  document.getElementById("atualizar").addEventListener("click", atualizar);
  atualizar();
  setInterval(() => { if (!document.hidden) atualizar(); }, 15000);
})();
