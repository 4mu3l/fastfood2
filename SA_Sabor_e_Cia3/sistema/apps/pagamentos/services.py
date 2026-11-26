from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.core.utils import decimal_ou_none, dinheiro, formatar_brl
from apps.pedidos.models import Pedido, StatusPedido

from .models import FormaPagamento, Pagamento


def normalizar_pagamentos(pagamentos) -> list[tuple[str, Decimal]]:
    if not isinstance(pagamentos, list):
        raise ValidationError("Os pagamentos informados são inválidos.")
    resultado = []
    for pagamento in pagamentos:
        if not isinstance(pagamento, dict):
            raise ValidationError("Os pagamentos informados são inválidos.")
        forma = pagamento.get("forma")
        valor = decimal_ou_none(pagamento.get("valor"))
        if forma not in FormaPagamento.values:
            raise ValidationError("Selecione uma forma de pagamento válida.")
        if valor is None or valor <= 0:
            raise ValidationError("Cada pagamento deve ter valor maior que zero.")
        resultado.append((forma, dinheiro(valor)))
    return resultado


def total_pago(pedido) -> Decimal:
    return sum(pedido.pagamentos.filter(estornado_em__isnull=True).values_list("valor", flat=True), Decimal("0.00"))


@transaction.atomic
def registrar_pagamentos(pedido, pagamentos, usuario=None) -> list[Pagamento]:
    """Registra cada forma individualmente, sem ultrapassar o total do pedido."""
    pedido = Pedido.objects.select_for_update().get(pk=pedido.pk)
    if pedido.status == StatusPedido.CANCELADO:
        raise ValidationError("Não é possível registrar pagamento em pedido cancelado.")
    itens = normalizar_pagamentos(pagamentos)
    if not itens:
        raise ValidationError("Informe ao menos um pagamento.")
    saldo = pedido.valor_total - total_pago(pedido)
    soma = sum((valor for _, valor in itens), Decimal("0.00"))
    if soma > saldo:
        raise ValidationError(
            f"Os pagamentos somam {formatar_brl(soma)}, mas o saldo do pedido é {formatar_brl(saldo)}."
        )
    return [
        Pagamento.objects.create(pedido=pedido, forma=forma, valor=valor, registrado_por=usuario)
        for forma, valor in itens
    ]


@transaction.atomic
def estornar_pagamento(pagamento, usuario=None) -> Pagamento:
    pedido = Pedido.objects.select_for_update().get(pk=pagamento.pedido_id)
    pagamento = Pagamento.objects.select_for_update().get(pk=pagamento.pk)
    if pagamento.estornado_em:
        raise ValidationError("Este pagamento já foi estornado.")
    if pedido.status == StatusPedido.CONCLUIDO:
        raise ValidationError("Pedidos concluídos não têm pagamentos estornados.")
    pagamento.estornado_em = timezone.now()
    pagamento.save(update_fields=["estornado_em"])
    return pagamento
