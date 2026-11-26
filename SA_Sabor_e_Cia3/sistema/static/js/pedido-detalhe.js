(function () {
  "use strict";
  const { api, toast, brl, abrirModal, fecharModal } = window.Sabor;
  const raiz = document.getElementById("pedido");
  const modalCancelar = document.getElementById("modal-cancelar");

  async function aplicar(status, observacao, botao) {
    botao.disabled = true;
    try {
      await api(raiz.dataset.urlStatus, { metodo: "POST", dados: { status, observacao } });
      window.location.reload();
    } catch (erro) {
      toast(erro.message, "error");
      botao.disabled = false;
    }
  }

  raiz.querySelectorAll("[data-status]").forEach((botao) => {
    botao.addEventListener("click", () => {
      if (botao.dataset.status === "cancelado") abrirModal(modalCancelar);
      else aplicar(botao.dataset.status, "", botao);
    });
  });

  modalCancelar?.querySelector("[data-confirmar]").addEventListener("click", (evento) => {
    const motivo = modalCancelar.querySelector("textarea").value.trim();
    if (!motivo) {
      toast("Informe o motivo do cancelamento.", "warning");
      return;
    }
    fecharModal(modalCancelar);
    aplicar("cancelado", motivo, evento.currentTarget);
  });

  const formulario = document.getElementById("form-pagamento");
  if (formulario) {
    const linhas = formulario.querySelector("[data-linhas]");
    const saldo = Number(formulario.dataset.saldo);
    const restante = formulario.querySelector("[data-restante]");

    const atualizar = () => {
      const soma = [...linhas.querySelectorAll('[name="valor"]')].reduce((t, c) => t + (Number(c.value) || 0), 0);
      const falta = Math.round((saldo - soma) * 100) / 100;
      restante.textContent = falta >= 0 ? `Restante: ${brl(falta)}` : `Excede em ${brl(-falta)}`;
      restante.classList.toggle("erro-texto", falta < 0);
    };

    formulario.querySelector("[data-adicionar-pagamento]").addEventListener("click", () => {
      const nova = linhas.firstElementChild.cloneNode(true);
      nova.querySelector('[name="valor"]').value = "";
      linhas.append(nova);
      atualizar();
    });
    linhas.addEventListener("input", atualizar);
    linhas.addEventListener("click", (evento) => {
      if (evento.target.closest("[data-remover-pagamento]") && linhas.children.length > 1) {
        evento.target.closest(".linha-pagamento").remove();
        atualizar();
      }
    });
    atualizar();
  }
})();
