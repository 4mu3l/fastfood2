"""Consultas de indicadores, sempre executadas diretamente no PostgreSQL."""
from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Count, DecimalField, F, Sum, Value
from django.db.models.functions import Coalesce, TruncDate
from django.utils import timezone

from apps.cardapio.models import Produto
from apps.estoque.models import Ingrediente
from apps.funcionarios.models import Funcionario
from apps.pedidos.models import ItemPedido, Pedido, StatusPedido

MOEDA = DecimalField(max_digits=14, decimal_places=2)
ZERO = Value(Decimal("0"), output_field=MOEDA)


def _pedidos_periodo(inicio, fim):
    return Pedido.objects.filter(criado_em__date__gte=inicio, criado_em__date__lte=fim)


def indicadores_do_dia():
    hoje = timezone.localdate()
    pedidos = _pedidos_periodo(hoje, hoje)
    return {
        "pedidos_dia": pedidos.count(),
        "faturamento_dia": pedidos.validos().aggregate(t=Coalesce(Sum("valor_total"), ZERO))["t"],
        "em_andamento": Pedido.objects.em_andamento().count(),
        "produtos": Produto.objects.count(),
        "produtos_disponiveis": Produto.objects.filter(disponivel=True).count(),
        "estoque_baixo": Ingrediente.objects.estoque_baixo().count(),
    }


def ingredientes_em_alerta(limite=6):
    return Ingrediente.objects.estoque_baixo().select_related("fornecedor").order_by("quantidade_estoque")[:limite]


def ultimos_pedidos(limite=7):
    return Pedido.objects.select_related("cliente", "mesa").prefetch_related("pagamentos")[:limite]


def produtos_mais_vendidos(inicio, fim, limite=8):
    """Ranking de produtos e combos, com a receita real dos itens."""
    itens = (
        ItemPedido.objects
        .filter(pedido__criado_em__date__gte=inicio, pedido__criado_em__date__lte=fim)
        .exclude(pedido__status=StatusPedido.CANCELADO)
        .com_subtotal().order_by()
    )
    linhas = []
    for campo in ("produto__nome", "combo__nome"):
        linhas += list(
            itens.filter(**{f"{campo.split('__')[0]}__isnull": False})
            .values(nome=F(campo)).annotate(quantidade=Sum("quantidade"), receita=Sum("valor_item"))
        )
    return sorted(linhas, key=lambda l: (-l["quantidade"], l["nome"]))[:limite]


def vendas_por_dia(inicio, fim):
    dados = {
        linha["dia"]: linha
        for linha in _pedidos_periodo(inicio, fim).validos().annotate(dia=TruncDate("criado_em"))
        .values("dia").annotate(total=Sum("valor_total"), pedidos=Count("id")).order_by("dia")
    }
    serie, dia = [], inicio
    while dia <= fim:
        linha = dados.get(dia, {})
        serie.append({"dia": dia, "total": linha.get("total", Decimal("0")), "pedidos": linha.get("pedidos", 0)})
        dia += timedelta(days=1)
    return serie


def pedidos_por_status(inicio, fim):
    contagem = dict(_pedidos_periodo(inicio, fim).order_by().values_list("status").annotate(c=Count("id")))
    return [{"status": s.value, "rotulo": s.label, "total": contagem.get(s.value, 0)} for s in StatusPedido]


def resumo_periodo(inicio, fim):
    dados = _pedidos_periodo(inicio, fim).validos().aggregate(
        total=Coalesce(Sum("valor_total"), ZERO), pedidos=Count("id")
    )
    dados["ticket"] = dados["total"] / dados["pedidos"] if dados["pedidos"] else Decimal("0")
    return dados


def comissoes_do_mes(ano: int, mes: int):
    """Comissão sobre pedidos concluídos, sem considerar a taxa de entrega."""
    inicio = date(ano, mes, 1)
    fim = date(ano, mes, monthrange(ano, mes)[1])
    linhas = (
        _pedidos_periodo(inicio, fim).filter(status=StatusPedido.CONCLUIDO).order_by()
        .values("atendente")
        .annotate(
            pedidos=Count("id"),
            vendas=Sum("valor_total"),
            taxas=Coalesce(Sum("entrega__taxa"), ZERO),
        )
    )
    funcionarios = Funcionario.objects.in_bulk([l["atendente"] for l in linhas])
    resultado = []
    for linha in linhas:
        funcionario = funcionarios[linha["atendente"]]
        base = linha["vendas"] - linha["taxas"]
        percentual = funcionario.percentual_comissao(min(fim, timezone.localdate()))
        resultado.append({
            "funcionario": funcionario, "pedidos": linha["pedidos"], "base": base,
            "percentual": percentual, "comissao": base * percentual / 100,
        })
    return sorted(resultado, key=lambda l: -l["comissao"])
