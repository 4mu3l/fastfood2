from django.utils import timezone

from .models import PromocaoProduto


def promocoes_vigentes(produto_ids=None, momento=None) -> dict:
    """Devolve, por produto, a promoção vigente com o menor preço."""
    momento = momento or timezone.now()
    itens = PromocaoProduto.objects.select_related("promocao", "produto").filter(
        promocao__data_inicio__lte=momento, promocao__data_fim__gte=momento
    )
    if produto_ids is not None:
        itens = itens.filter(produto_id__in=produto_ids)
    melhores = {}
    for item in itens:
        preco = item.preco_aplicado()
        if preco >= item.produto.preco_base:
            continue
        atual = melhores.get(item.produto_id)
        if atual is None or preco < atual[0]:
            melhores[item.produto_id] = (preco, item.promocao)
    return melhores


def preco_vigente(produto, momento=None):
    preco, promocao = promocoes_vigentes([produto.pk], momento).get(produto.pk, (produto.preco_base, None))
    return preco, promocao
