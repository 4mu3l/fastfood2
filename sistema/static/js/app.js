// Funções usadas em todas as páginas.

// Desenha os ícones (<i data-lucide="nome">) da biblioteca Lucide.
lucide.createIcons();

// Abre e fecha o menu lateral no celular.
const botaoMenu = document.querySelector(".botao-menu");
if (botaoMenu) {
  botaoMenu.addEventListener("click", () => {
    document.querySelector(".menu").classList.toggle("aberto");
  });
}

// Botão "Adicionar linha" das listas internas (ingredientes, cargos, itens, pagamentos).
// Copia a linha modelo e troca __prefix__ pelo número da nova linha.
document.querySelectorAll("[data-adicionar]").forEach((botao) => {
  botao.addEventListener("click", () => {
    const prefixo = botao.dataset.adicionar;
    const total = document.getElementById(`id_${prefixo}-TOTAL_FORMS`);
    const modelo = document.getElementById(`modelo-${prefixo}`).innerHTML;
    const novaLinha = modelo.replaceAll("__prefix__", total.value);
    document.getElementById(`linhas-${prefixo}`).insertAdjacentHTML("beforeend", novaLinha);
    total.value = Number(total.value) + 1;
    document.dispatchEvent(new Event("linha-adicionada"));
  });
});
