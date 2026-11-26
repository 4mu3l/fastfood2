from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction

from apps.core import perfis
from apps.pedidos.models import Pedido, StatusPedido

from .models import Entrega, Entregador, FaixaTaxaEntrega, StatusEntrega


def taxa_por_distancia(distancia: Decimal | None) -> Decimal | None:
    if distancia is None:
        return None
    faixa = FaixaTaxaEntrega.objects.filter(distancia_maxima_km__gte=distancia).order_by("distancia_maxima_km").first()
    return faixa.valor if faixa else None


def validar_entregador(entregador: Entregador) -> None:
    if not entregador.ativo or not entregador.funcionario.tem_perfil(perfis.ENTREGADOR):
        raise ValidationError(f"{entregador} não está ativo como entregador.")


def entregadores_disponiveis():
    ids = [e.pk for e in Entregador.objects.filter(ativo=True).select_related("funcionario")
           if e.funcionario.tem_perfil(perfis.ENTREGADOR)]
    return Entregador.objects.filter(pk__in=ids).select_related("funcionario")


@transaction.atomic
def definir_entregador(entrega: Entrega, entregador: Entregador) -> Entrega:
    Pedido.objects.select_for_update().get(pk=entrega.pedido_id)
    entrega = Entrega.objects.select_for_update().get(pk=entrega.pk)
    if entrega.status not in (StatusEntrega.AGUARDANDO, StatusEntrega.ATRIBUIDA):
        raise ValidationError("O entregador só pode ser definido antes da saída para entrega.")
    validar_entregador(entregador)
    entrega.entregador = entregador
    entrega.status = StatusEntrega.ATRIBUIDA
    entrega.save(update_fields=["entregador", "status"])
    return entrega


def sincronizar_com_pedido(pedido: Pedido) -> None:
    entrega = Entrega.objects.select_for_update().filter(pedido=pedido).first()
    if not entrega:
        return
    novo = {
        StatusPedido.SAIU_ENTREGA: StatusEntrega.EM_ROTA,
        StatusPedido.CONCLUIDO: StatusEntrega.ENTREGUE,
        StatusPedido.CANCELADO: StatusEntrega.CANCELADA,
    }.get(pedido.status)
    if novo and entrega.status != novo:
        entrega.status = novo
        entrega.save(update_fields=["status"])
    pedido.entrega = entrega
