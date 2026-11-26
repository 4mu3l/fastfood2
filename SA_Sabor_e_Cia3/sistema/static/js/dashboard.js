(function () {
  "use strict";
  const { api, brl, toast } = window.Sabor;
  const raiz = document.getElementById("dashboard");
  const COR_MARCA = "#D97706";
  const TINTA = "#55585F";
  const GRADE = "#EFEEE9";
  const graficos = {};

  Chart.defaults.font.family = '"Inter", system-ui, sans-serif';
  Chart.defaults.font.size = 12;
  Chart.defaults.color = TINTA;
  Chart.defaults.animation.duration = 250;

  const dica = {
    backgroundColor: "#202124", padding: 10, cornerRadius: 8, displayColors: false,
    titleFont: { weight: "600" }, bodyFont: { weight: "500" },
  };

  const miraVertical = {
    id: "mira",
    afterDatasetsDraw(grafico) {
      const ativo = grafico.tooltip?.getActiveElements?.()[0];
      if (!ativo) return;
      const { ctx, chartArea } = grafico;
      ctx.save();
      ctx.strokeStyle = "#C7C6BE";
      ctx.beginPath();
      ctx.moveTo(ativo.element.x, chartArea.top);
      ctx.lineTo(ativo.element.x, chartArea.bottom);
      ctx.stroke();
      ctx.restore();
    },
  };

  function desenhar(id, configuracao) {
    graficos[id]?.destroy();
    graficos[id] = new Chart(document.getElementById(id), configuracao);
  }

  function vazio(id, semDados) {
    document.getElementById(id).hidden = semDados;
    document.querySelector(`[data-vazio="${id}"]`).hidden = !semDados;
  }

  function graficoVendas(dados) {
    desenhar("grafico-vendas", {
      type: "line",
      plugins: [miraVertical],
      data: {
        labels: dados.map((d) => d.dia),
        datasets: [{
          label: "Vendas", data: dados.map((d) => d.total), borderColor: COR_MARCA, borderWidth: 2,
          backgroundColor: "rgba(245, 158, 11, .12)", fill: true, tension: .25,
          pointRadius: dados.length <= 14 ? 3 : 0, pointBackgroundColor: COR_MARCA,
          pointBorderColor: "#fff", pointBorderWidth: 2, pointHoverRadius: 5,
        }],
      },
      options: {
        responsive: true, maintainAspectRatio: false,
        interaction: { mode: "index", intersect: false },
        plugins: {
          legend: { display: false },
          tooltip: { ...dica, callbacks: {
            label: (c) => brl(c.parsed.y),
            afterLabel: (c) => `${dados[c.dataIndex].pedidos} pedido(s)`,
          } },
        },
        scales: {
          x: { grid: { display: false }, border: { display: false }, ticks: { maxTicksLimit: 10, maxRotation: 0 } },
          y: {
            beginAtZero: true, grid: { color: GRADE }, border: { display: false },
            ticks: { maxTicksLimit: 5, callback: (v) => `R$ ${v.toLocaleString("pt-BR")}` },
          },
        },
      },
    });
  }

  function barrasHorizontais(id, rotulos, valores, cores, sufixo) {
    desenhar(id, {
      type: "bar",
      data: {
        labels: rotulos,
        datasets: [{
          data: valores, backgroundColor: cores, borderRadius: 4, borderSkipped: "start",
          barThickness: 16,
        }],
      },
      options: {
        indexAxis: "y", responsive: true, maintainAspectRatio: false,
        layout: { padding: { right: 26 } },
        plugins: {
          legend: { display: false },
          tooltip: { ...dica, callbacks: { label: (c) => `${c.parsed.x} ${sufixo}` } },
        },
        scales: {
          x: { display: false, beginAtZero: true },
          y: { grid: { display: false }, border: { display: false }, ticks: { autoSkip: false } },
        },
      },
      plugins: [{
        id: "rotuloValor",
        afterDatasetsDraw(grafico) {
          const { ctx } = grafico;
          ctx.save();
          ctx.fillStyle = "#1C1D20";
          ctx.font = '600 12px "Inter", system-ui, sans-serif';
          ctx.textBaseline = "middle";
          grafico.getDatasetMeta(0).data.forEach((barra, i) => {
            ctx.fillText(valores[i], barra.x + 6, barra.y);
          });
          ctx.restore();
        },
      }],
    });
  }

  async function carregar(dias) {
    try {
      const dados = await api(`${raiz.dataset.urlGraficos}?dias=${dias}`);
      vazio("grafico-vendas", !dados.vendas.some((d) => d.total > 0));
      graficoVendas(dados.vendas);
      vazio("grafico-produtos", dados.produtos.length === 0);
      barrasHorizontais(
        "grafico-produtos", dados.produtos.map((p) => p.nome), dados.produtos.map((p) => p.quantidade),
        COR_MARCA, "vendido(s)",
      );
      vazio("grafico-status", !dados.status.some((s) => s.total > 0));
      barrasHorizontais(
        "grafico-status", dados.status.map((s) => s.rotulo), dados.status.map((s) => s.total),
        COR_MARCA, "pedido(s)",
      );
    } catch (erro) {
      toast(erro.message, "error");
    }
  }

  document.querySelectorAll("#periodo button").forEach((botao) => {
    botao.addEventListener("click", () => {
      document.querySelectorAll("#periodo button").forEach((b) => {
        b.classList.toggle("ativo", b === botao);
        b.setAttribute("aria-pressed", b === botao);
      });
      carregar(botao.dataset.dias);
    });
  });

  carregar(7);
})();
