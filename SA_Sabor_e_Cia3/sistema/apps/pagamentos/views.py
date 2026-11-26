from django.contrib import messages
from django.contrib.auth.decorators import permission_required
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.core.crud import Coluna, Crud, Filtro, mensagens_de_erro
from apps.pedidos.services import pedidos_visiveis

from .models import FormaPagamento, Pagamento
from .services import estornar_pagamento, registrar_pagamentos


class PagamentoCrud(Crud):
    model = Pagamento
    namespace = "pagamentos"
    nome = "pagamento"
    prefixo = ""
    titulo = "Pagamentos"
    singular = "pagamento"
    icone = "wallet"
    descricao = "Cada forma de pagamento é registrada individualmente."
    busca = ("pedido__cliente__nome", "pedido__id")
    select_related = ("pedido__cliente", "registrado_por")
    ordenacao = ("-criado_em", "-id")
    permite_criar = False
    permite_editar = False
    permite_excluir = False
    filtros = (Filtro("forma", "Forma", "forma", lambda: FormaPagamento.choices),)
    colunas = (
        Coluna("Data e hora", "criado_em", "datahora"),
        Coluna("Pedido", "pedido__codigo", "forte"),
        Coluna("Cliente", lambda p: p.pedido.cliente.nome if p.pedido.cliente_id else "Não identificado"),
        Coluna("Forma", "get_forma_display"),
        Coluna("Valor", "valor", "moeda"),
        Coluna("Situação", lambda p: ("Estornado", "neutral") if p.estornado_em else ("Confirmado", "green"), "badge"),
    )

    @classmethod
    def link_detalhe(cls, pagamento):
        return reverse("pedidos:pedido_detalhe", args=[pagamento.pedido_id])


@require_POST
@permission_required("pagamentos.add_pagamento", raise_exception=True)
def registrar(request, pedido_id):
    pedido = get_object_or_404(pedidos_visiveis(request.user), pk=pedido_id)
    formas = request.POST.getlist("forma")
    valores = request.POST.getlist("valor")
    pagamentos = [{"forma": f, "valor": v} for f, v in zip(formas, valores) if f or v]
    try:
        registrar_pagamentos(pedido, pagamentos, request.user)
    except ValidationError as erro:
        for mensagem in mensagens_de_erro(erro):
            messages.error(request, mensagem)
    else:
        messages.success(request, "Pagamento registrado.")
    return redirect("pedidos:pedido_detalhe", pk=pedido.pk)


@require_POST
@permission_required("pagamentos.change_pagamento", raise_exception=True)
def estornar(request, pk):
    pagamento = get_object_or_404(Pagamento, pk=pk)
    try:
        estornar_pagamento(pagamento, request.user)
    except ValidationError as erro:
        for mensagem in mensagens_de_erro(erro):
            messages.error(request, mensagem)
    else:
        messages.success(request, "Pagamento estornado.")
    return redirect("pedidos:pedido_detalhe", pk=pagamento.pedido_id)
