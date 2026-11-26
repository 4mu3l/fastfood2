from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import DecimalField, ExpressionWrapper, F, Sum

from apps.cardapio.models import Adicional, ComposicaoProduto, ItemCombo
from apps.core.utils import formatar_quantidade

from .models import TIPOS_DE_SAIDA, Ingrediente, MovimentacaoEstoque, TipoMovimentacao

QUANTIDADE = DecimalField(max_digits=16, decimal_places=3)


@dataclass
class LinhaConsumo:
    produto_id: int | None
    combo_id: int | None
    quantidade: int
    adicionais: list = field(default_factory=list)  # (adicional_id, quantidade)


def calcular_necessidades(linhas: list[LinhaConsumo]) -> dict[int, Decimal]:
    """Soma, por ingrediente, o consumo de produtos, combos e adicionais."""
    combos = {l.combo_id for l in linhas if l.combo_id}
    itens_combo = defaultdict(list)
    for item in ItemCombo.objects.filter(combo_id__in=combos):
        itens_combo[item.combo_id].append((item.produto_id, item.quantidade))

    produtos = {l.produto_id for l in linhas if l.produto_id}
    produtos.update(p for lista in itens_combo.values() for p, _ in lista)
    composicao = defaultdict(list)
    for item in ComposicaoProduto.objects.filter(produto_id__in=produtos):
        composicao[item.produto_id].append((item.ingrediente_id, item.quantidade))

    adicionais = {a for l in linhas for a, _ in l.adicionais}
    consumo_adicional = {
        a.pk: (a.ingrediente_id, a.quantidade_ingrediente)
        for a in Adicional.objects.filter(pk__in=adicionais, ingrediente__isnull=False)
    }

    total = defaultdict(lambda: Decimal("0"))
    for linha in linhas:
        unidades = (
            [(linha.produto_id, 1)] if linha.produto_id else itens_combo.get(linha.combo_id, [])
        )
        for produto_id, fator in unidades:
            for ingrediente_id, quantidade in composicao.get(produto_id, []):
                total[ingrediente_id] += quantidade * fator * linha.quantidade
        for adicional_id, quantidade in linha.adicionais:
            if adicional_id in consumo_adicional:
                ingrediente_id, por_unidade = consumo_adicional[adicional_id]
                total[ingrediente_id] += por_unidade * quantidade * linha.quantidade
    return dict(total)


def faltas_de_estoque(necessidades: dict[int, Decimal]) -> list[str]:
    faltas = []
    for ingrediente in Ingrediente.objects.filter(pk__in=necessidades):
        necessario = necessidades[ingrediente.pk]
        if ingrediente.quantidade_estoque < necessario:
            faltas.append(
                f"Estoque insuficiente de {ingrediente.nome}: necessário "
                f"{formatar_quantidade(necessario)} {ingrediente.unidade}, disponível "
                f"{formatar_quantidade(ingrediente.quantidade_estoque)} {ingrediente.unidade}."
            )
    return faltas


def linhas_do_pedido(pedido) -> list[LinhaConsumo]:
    return [
        LinhaConsumo(
            item.produto_id, item.combo_id, item.quantidade,
            [(a.adicional_id, a.quantidade) for a in item.adicionais.all()],
        )
        for item in pedido.itens.prefetch_related("adicionais")
    ]


@transaction.atomic
def baixar_estoque_do_pedido(pedido, usuario=None) -> bool:
    """Dá baixa uma única vez por pedido. Repetir a chamada não altera o saldo."""
    if MovimentacaoEstoque.objects.filter(pedido=pedido, tipo=TipoMovimentacao.SAIDA_PEDIDO).exists():
        return False
    necessidades = calcular_necessidades(linhas_do_pedido(pedido))
    ingredientes = list(Ingrediente.objects.select_for_update().filter(pk__in=necessidades).order_by("pk"))
    faltas = faltas_de_estoque(necessidades)
    if faltas:
        raise ValidationError(faltas)
    for ingrediente in ingredientes:
        quantidade = necessidades[ingrediente.pk]
        ingrediente.quantidade_estoque -= quantidade
        ingrediente.save(update_fields=["quantidade_estoque"])
        MovimentacaoEstoque.objects.create(
            ingrediente=ingrediente, tipo=TipoMovimentacao.SAIDA_PEDIDO, quantidade=quantidade,
            saldo_apos=ingrediente.quantidade_estoque, pedido=pedido, usuario=usuario,
            observacao=f"Baixa do pedido {pedido.codigo}",
        )
    return True


@transaction.atomic
def registrar_movimentacao(ingrediente, tipo, quantidade, usuario=None, observacao=""):
    if tipo == TipoMovimentacao.SAIDA_PEDIDO:
        raise ValidationError("Saídas por pedido são registradas automaticamente.")
    if quantidade <= 0:
        raise ValidationError("A quantidade deve ser maior que zero.")
    ingrediente = Ingrediente.objects.select_for_update().get(pk=ingrediente.pk)
    if tipo in TIPOS_DE_SAIDA:
        if ingrediente.quantidade_estoque < quantidade:
            raise ValidationError(
                f"Saldo insuficiente: há {formatar_quantidade(ingrediente.quantidade_estoque)} "
                f"{ingrediente.unidade} de {ingrediente.nome}."
            )
        ingrediente.quantidade_estoque -= quantidade
    else:
        ingrediente.quantidade_estoque += quantidade
    ingrediente.save(update_fields=["quantidade_estoque"])
    return MovimentacaoEstoque.objects.create(
        ingrediente=ingrediente, tipo=tipo, quantidade=quantidade,
        saldo_apos=ingrediente.quantidade_estoque, usuario=usuario, observacao=observacao,
    )


def consumo_estimado(inicio, fim) -> list[dict]:
    """Consumo teórico no período, calculado pela composição dos itens vendidos."""
    from apps.pedidos.models import ItemPedido, ItemPedidoAdicional, StatusPedido

    itens = ItemPedido.objects.filter(
        pedido__criado_em__date__gte=inicio, pedido__criado_em__date__lte=fim
    ).exclude(pedido__status=StatusPedido.CANCELADO).order_by()
    produtos = (
        itens.filter(produto__composicao__isnull=False)
        .values(ingrediente=F("produto__composicao__ingrediente_id"))
        .annotate(total=Sum(ExpressionWrapper(
            F("quantidade") * F("produto__composicao__quantidade"), output_field=QUANTIDADE
        )))
    )
    combos = (
        itens.filter(combo__itens__produto__composicao__isnull=False)
        .values(ingrediente=F("combo__itens__produto__composicao__ingrediente_id"))
        .annotate(total=Sum(ExpressionWrapper(
            F("quantidade") * F("combo__itens__quantidade") * F("combo__itens__produto__composicao__quantidade"),
            output_field=QUANTIDADE,
        )))
    )
    adicionais = (
        ItemPedidoAdicional.objects.filter(
            adicional__ingrediente__isnull=False,
            item__pedido__criado_em__date__gte=inicio, item__pedido__criado_em__date__lte=fim,
        )
        .exclude(item__pedido__status=StatusPedido.CANCELADO).order_by()
        .values(ingrediente=F("adicional__ingrediente_id"))
        .annotate(total=Sum(ExpressionWrapper(
            F("adicional__quantidade_ingrediente") * F("quantidade") * F("item__quantidade"),
            output_field=QUANTIDADE,
        )))
    )
    total = defaultdict(lambda: Decimal("0"))
    for consulta in (produtos, combos, adicionais):
        for linha in consulta:
            total[linha["ingrediente"]] += linha["total"]

    baixado = dict(
        MovimentacaoEstoque.objects
        .filter(tipo=TipoMovimentacao.SAIDA_PEDIDO, pedido__criado_em__date__gte=inicio,
                pedido__criado_em__date__lte=fim)
        .values_list("ingrediente_id").annotate(total=Sum("quantidade"))
    )
    resultado = []
    for ingrediente in Ingrediente.objects.filter(pk__in=total).select_related("fornecedor"):
        resultado.append({
            "ingrediente": ingrediente,
            "estimado": total[ingrediente.pk],
            "baixado": baixado.get(ingrediente.pk, Decimal("0")),
        })
    return sorted(resultado, key=lambda linha: linha["ingrediente"].nome)
