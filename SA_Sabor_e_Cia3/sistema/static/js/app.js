/* Comportamentos compartilhados por todas as telas. */
(function () {
  "use strict";

  const csrf = () => document.querySelector('meta[name="csrf-token"]')?.content || "";

  function el(tag, atributos = {}, filhos = []) {
    const elemento = document.createElement(tag);
    for (const [chave, valor] of Object.entries(atributos)) {
      if (valor === null || valor === undefined || valor === false) continue;
      if (chave === "class") elemento.className = valor;
      else if (chave === "text") elemento.textContent = valor;
      else if (chave.startsWith("on")) elemento.addEventListener(chave.slice(2), valor);
      else if (valor === true) elemento.setAttribute(chave, "");
      else elemento.setAttribute(chave, valor);
    }
    for (const filho of [].concat(filhos)) {
      if (filho !== null && filho !== undefined && filho !== false) {
        elemento.append(filho);
      }
    }
    return elemento;
  }

  const icone = (nome) => el("i", { "data-lucide": nome });
  const desenharIcones = () => window.lucide?.createIcons();

  const formatoBRL = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });
  const brl = (valor) => formatoBRL.format(Number(valor) || 0);

  function toast(mensagem, tipo = "info") {
    const area = document.getElementById("toasts");
    const icones = { success: "circle-check", error: "circle-alert", warning: "triangle-alert", info: "info" };
    const item = el("div", { class: `toast ${tipo}`, role: "status" }, [
      icone(icones[tipo] || "info"),
      el("span", { text: mensagem }),
      el("button", { type: "button", "aria-label": "Fechar", onclick: () => item.remove() }, icone("x")),
    ]);
    area.append(item);
    desenharIcones();
    setTimeout(() => item.remove(), tipo === "error" ? 8000 : 4500);
  }

  async function api(url, { metodo = "GET", dados } = {}) {
    let resposta;
    try {
      resposta = await fetch(url, {
        method: metodo,
        credentials: "same-origin",
        headers: {
          Accept: "application/json",
          ...(dados !== undefined ? { "Content-Type": "application/json", "X-CSRFToken": csrf() } : {}),
        },
        body: dados !== undefined ? JSON.stringify(dados) : undefined,
      });
    } catch {
      throw new Error("Sem conexão com o servidor. Tente novamente.");
    }
    const tipo = resposta.headers.get("content-type") || "";
    if (!tipo.includes("application/json")) {
      if (resposta.redirected) throw new Error("Sua sessão expirou. Entre novamente.");
      if (resposta.status === 403) throw new Error("Você não tem permissão para esta ação.");
      throw new Error("O servidor não conseguiu concluir a operação.");
    }
    const corpo = await resposta.json();
    if (!resposta.ok) {
      const erro = new Error((corpo.erros || ["Não foi possível concluir a operação."]).join(" "));
      erro.lista = corpo.erros || [];
      throw erro;
    }
    return corpo;
  }

  function abrirModal(modal) {
    modal.hidden = false;
    modal.querySelector("input:not([type=hidden]), select, textarea, button.primario")?.focus();
  }
  const fecharModal = (modal) => { modal.hidden = true; };

  function iniciarModais() {
    document.addEventListener("click", (evento) => {
      const abrir = evento.target.closest("[data-abrir-modal]");
      if (abrir) abrirModal(document.getElementById(abrir.dataset.abrirModal));
      if (evento.target.closest("[data-fechar-modal]")) fecharModal(evento.target.closest(".modal-fundo"));
      if (evento.target.classList.contains("modal-fundo")) fecharModal(evento.target);
    });
    document.addEventListener("keydown", (evento) => {
      if (evento.key !== "Escape") return;
      document.querySelectorAll(".modal-fundo:not([hidden])").forEach(fecharModal);
    });
  }

  function iniciarExclusao() {
    const modal = document.getElementById("modal-excluir");
    if (!modal) return;
    document.addEventListener("click", (evento) => {
      const botao = evento.target.closest("[data-excluir]");
      if (!botao) return;
      modal.querySelector("form").action = botao.dataset.excluir;
      modal.querySelector("[data-nome]").textContent = botao.dataset.nome;
      abrirModal(modal);
    });
  }

  function iniciarMenu() {
    const app = document.querySelector(".app");
    document.querySelector(".menu-botao")?.addEventListener("click", () => app.classList.add("menu-aberto"));
    document.querySelector(".menu-fundo")?.addEventListener("click", () => app.classList.remove("menu-aberto"));
    document.querySelector(".menu a.ativo")?.scrollIntoView({ block: "nearest" });
  }

  function iniciarFormsets() {
    document.querySelectorAll("[data-formset]").forEach((area) => {
      const prefixo = area.dataset.formset;
      const total = area.querySelector(`[name="${prefixo}-TOTAL_FORMS"]`);
      const linhas = area.querySelector("[data-linhas]");
      const modelo = area.querySelector("template");
      area.querySelector("[data-adicionar]").addEventListener("click", () => {
        const indice = Number(total.value);
        const apoio = document.createElement("div");
        apoio.innerHTML = modelo.innerHTML.replaceAll("__prefix__", indice);
        const linha = apoio.firstElementChild;
        linhas.append(linha);
        total.value = indice + 1;
        desenharIcones();
        linha.querySelector("input:not([type=hidden]), select")?.focus();
      });
      area.addEventListener("click", (evento) => {
        const botao = evento.target.closest("[data-remover]");
        if (!botao) return;
        const linha = botao.closest(".formset-linha");
        const apagar = linha.querySelector('input[name$="-DELETE"]');
        if (apagar) apagar.checked = true;
        linha.hidden = true;
        linha.querySelectorAll("[required]").forEach((c) => c.removeAttribute("required"));
      });
    });
  }

  function iniciarFiltros() {
    document.querySelectorAll("[data-filtro-auto]").forEach((campo) => {
      campo.addEventListener("change", () => campo.form.requestSubmit());
    });
  }

  function iniciarEnvios() {
    document.addEventListener("submit", (evento) => {
      const botao = evento.target.querySelector("button[type=submit][data-enviando]");
      if (!botao) return;
      setTimeout(() => {
        botao.disabled = true;
        botao.textContent = botao.dataset.enviando;
      });
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    desenharIcones();
    iniciarModais();
    iniciarExclusao();
    iniciarMenu();
    iniciarFormsets();
    iniciarFiltros();
    iniciarEnvios();
    document.querySelectorAll("#mensagens-servidor [data-mensagem]").forEach((m) => {
      toast(m.dataset.mensagem, m.dataset.tipo);
    });
  });

  window.Sabor = { api, brl, el, icone, toast, desenharIcones, abrirModal, fecharModal };
})();
