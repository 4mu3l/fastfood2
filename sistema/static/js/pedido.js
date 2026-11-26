// Tela de novo pedido: mostra só os campos da modalidade escolhida
// e calcula o total enquanto o atendente preenche.
// O valor oficial é recalculado no servidor quando o pedido é salvo.

let precos = { produtos: {}, combos: {}, variacoes: {}, adicionais: {}, faixas: [], cupons: {} };

function numero(valor) {
  return Number(valor) || 0;
}

function emReais(valor) {
  return "R$ " + valor.toFixed(2).replace(".", ",");
}

function mostrarCamposDaModalidade() {
  const modalidade = document.getElementById("id_modalidade").value;
  document.getElementById("campo-mesa").hidden = modalidade !== "local";
  for (const nome of ["endereco", "entregador", "distancia_km", "taxa_entrega"]) {
    document.getElementById(`campo-${nome}`).hidden = modalidade !== "delivery";
  }
  calcularTotal();
}

function taxaDeEntrega() {
  if (document.getElementById("id_modalidade").value !== "delivery") return 0;
  const taxaDigitada = document.getElementById("id_taxa_entrega").value;
  if (taxaDigitada !== "") return numero(taxaDigitada);
  // Sem taxa digitada: usa a primeira faixa que atende a distância.
  const distancia = numero(document.getElementById("id_distancia_km").value);
  const faixa = precos.faixas.find(([limite]) => distancia <= limite);
  return faixa ? faixa[1] : 0;
}

function calcularTotal() {
  // Soma os itens: (preço do produto ou combo + variações + adicionais) × quantidade.
  let subtotal = 0;
  document.querySelectorAll("#linhas-itens .linha-lista").forEach((linha) => {
    const apagar = linha.querySelector("input[name$='-DELETE']");
    if (apagar && apagar.checked) return;
    const produto = linha.querySelector("select[name$='-produto']").value;
    const combo = linha.querySelector("select[name$='-combo']").value;
    let unidade = produto ? numero(precos.produtos[produto]) : numero(precos.combos[combo]);
    linha.querySelectorAll("select[name$='-variacoes'] option:checked").forEach((opcao) => {
      unidade += numero(precos.variacoes[opcao.value]);
    });
    linha.querySelectorAll("select[name$='-adicionais'] option:checked").forEach((opcao) => {
      unidade += numero(precos.adicionais[opcao.value]);
    });
    subtotal += unidade * numero(linha.querySelector("input[name$='-quantidade']").value);
  });

  // Desconto do cupom (o servidor confere se o cliente já usou).
  let desconto = 0;
  const cupom = precos.cupons[document.getElementById("id_cupom").value.trim().toUpperCase()];
  if (cupom) {
    desconto = cupom[0] === "percentual" ? subtotal * cupom[1] / 100 : cupom[1];
    desconto = Math.min(desconto, subtotal);
  }

  const total = subtotal - desconto + taxaDeEntrega();
  let pago = 0;
  document.querySelectorAll("#linhas-pagamentos input[name$='-valor']").forEach((entrada) => {
    pago += numero(entrada.value);
  });

  document.getElementById("total").textContent = emReais(total);
  const falta = total - pago;
  document.getElementById("falta-pagar").textContent = Math.abs(falta) < 0.005
    ? "Pagamento confere com o total."
    : `Falta distribuir ${emReais(falta)} nos pagamentos.`;
}

async function carregarPrecos() {
  // Busca os preços no servidor (rota /api/precos/) com fetch.
  try {
    const resposta = await fetch("/api/precos/");
    precos = await resposta.json();
  } catch {
    document.getElementById("falta-pagar").textContent = "Não foi possível carregar os preços.";
  }
  calcularTotal();
}

document.getElementById("id_modalidade").addEventListener("change", mostrarCamposDaModalidade);
document.getElementById("form-pedido").addEventListener("input", calcularTotal);
document.getElementById("form-pedido").addEventListener("change", calcularTotal);
document.addEventListener("linha-adicionada", calcularTotal);
mostrarCamposDaModalidade();
carregarPrecos();
