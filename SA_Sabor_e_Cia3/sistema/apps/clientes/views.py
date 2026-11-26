from django.contrib.auth.decorators import permission_required
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, Max, Q, Sum
from django.http import JsonResponse
from django.views.decorators.http import require_GET, require_POST

from apps.core.api import api_json
from apps.core.crud import Coluna, Crud

from .forms import ClienteForm, EnderecoForm, EnderecoFormSet
from .models import Cliente


class ClienteCrud(Crud):
    model = Cliente
    form_class = ClienteForm
    namespace = "clientes"
    nome = "cliente"
    prefixo = ""
    titulo = "Clientes"
    singular = "cliente"
    icone = "users"
    descricao = "Cadastro, endereços e histórico de pedidos."
    busca = ("nome", "telefone", "email")
    template_detalhe = "clientes/detalhe.html"
    formsets = (("enderecos", "Endereços", EnderecoFormSet, "Obrigatório para pedidos de delivery."),)
    colunas = (
        Coluna("Nome", "nome", "forte"),
        Coluna("Telefone", "telefone"),
        Coluna("E-mail", lambda c: c.email or "—"),
        Coluna("Pedidos", "num_pedidos"),
        Coluna("Total gasto", lambda c: c.total_gasto or 0, "moeda"),
        Coluna("Último pedido", "ultimo_pedido", "datahora"),
    )

    @classmethod
    def consulta(cls, request):
        validos = ~Q(pedidos__status="cancelado")
        return Cliente.objects.annotate(
            num_pedidos=Count("pedidos", filter=validos),
            total_gasto=Sum("pedidos__valor_total", filter=validos),
            ultimo_pedido=Max("pedidos__criado_em"),
        ).order_by("nome")

    @classmethod
    def contexto_detalhe(cls, request, cliente):
        pedidos = cliente.pedidos.select_related("mesa", "atendente").order_by("-criado_em")
        return {
            "pedidos": pedidos[:50],
            "enderecos": cliente.enderecos_ativos,
            "cupons": cliente.cupons_utilizados.select_related("cupom", "pedido"),
        }


def _endereco_json(endereco):
    return {"id": endereco.pk, "texto": str(endereco), "principal": endereco.principal}


def _cliente_json(cliente):
    return {
        "id": cliente.pk, "nome": cliente.nome, "telefone": cliente.telefone,
        "enderecos": [_endereco_json(e) for e in cliente.enderecos_ativos],
    }


@require_GET
@permission_required("clientes.view_cliente", raise_exception=True)
def api_buscar(request):
    termo = request.GET.get("q", "").strip()
    clientes = Cliente.objects.prefetch_related("enderecos")
    if termo:
        clientes = clientes.filter(Q(nome__icontains=termo) | Q(telefone__icontains=termo))
    return JsonResponse({"clientes": [_cliente_json(c) for c in clientes[:8]]})


@require_POST
@permission_required("clientes.add_cliente", raise_exception=True)
@api_json
def api_cadastro_rapido(request):
    form = ClienteForm(request.dados)
    dados_endereco = request.dados.get("endereco")
    form_endereco = EnderecoForm({**dados_endereco, "principal": True}) if dados_endereco else None
    erros = []
    if not form.is_valid():
        erros += [m for lista in form.errors.values() for m in lista]
    if form_endereco is not None and not form_endereco.is_valid():
        erros += [f"{form_endereco.fields[c].label}: {m}" if c in form_endereco.fields else m
                  for c, lista in form_endereco.errors.items() for m in lista]
    if erros:
        raise ValidationError(erros)
    with transaction.atomic():
        cliente = form.save()
        if form_endereco is not None:
            endereco = form_endereco.save(commit=False)
            endereco.cliente = cliente
            endereco.save()
    return JsonResponse({"cliente": _cliente_json(cliente)}, status=201)
