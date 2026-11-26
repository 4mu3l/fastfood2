// Gráficos da página inicial. Os dados vêm do servidor em JSON (rota /api/graficos/).

const LARANJA = "#D97706";

function desenharBarras(id, nomes, valores, horizontal) {
  new Chart(document.getElementById(id), {
    type: "bar",
    data: { labels: nomes, datasets: [{ data: valores, backgroundColor: LARANJA, borderRadius: 4 }] },
    options: {
      indexAxis: horizontal ? "y" : "x",
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
    },
  });
}

async function carregarGraficos() {
  const aviso = document.getElementById("aviso-graficos");
  try {
    const resposta = await fetch("/api/graficos/");
    if (!resposta.ok) throw new Error();
    const dados = await resposta.json();

    new Chart(document.getElementById("grafico-vendas"), {
      type: "line",
      data: {
        labels: dados.vendas.map((v) => v.dia),
        datasets: [{ data: dados.vendas.map((v) => v.total), borderColor: LARANJA, backgroundColor: "rgba(245,158,11,.15)", fill: true, tension: 0.3 }],
      },
      options: {
        maintainAspectRatio: false,
        plugins: { legend: { display: false }, tooltip: { callbacks: { label: (c) => `R$ ${c.parsed.y.toFixed(2).replace(".", ",")}` } } },
      },
    });
    desenharBarras("grafico-produtos", dados.produtos.map((p) => p.nome), dados.produtos.map((p) => p.quantidade), true);
    desenharBarras("grafico-status", dados.status.map((s) => s.nome), dados.status.map((s) => s.quantidade), true);
  } catch {
    aviso.hidden = false;
  }
}

carregarGraficos();
