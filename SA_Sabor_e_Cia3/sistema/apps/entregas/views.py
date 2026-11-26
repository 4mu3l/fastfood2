from django.contrib import messages
from django.contrib.auth.decorators import permission_required
from django.core.exceptions import ValidationError
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_GET, require_POST

from apps.core import perfis
from apps.core.api import api_json
from apps.core.crud import Coluna, Crud, Filtro, mensagens_de_erro
from apps.core.perfis import perfis_do_usuario
from apps.core.templatetags.sabor import tom
from apps.core.utils import decimal_ou_none

from .forms import DefinirEntregadorForm, EntregadorForm, FaixaForm
from .models import Entrega, Entregador, FaixaTaxaEntrega, StatusEntrega
from .services import definir_entregador, taxa_por_distancia


class EntregadorCrud(Crud):
    model = Entregador
    form_class = EntregadorForm
    namespace = "entregas"
    nome = "entregador"
    prefixo = "entregadores/"
    titulo = "Entregadores"
    singular = "entregador"
    icone = "bike"
    descricao = "Equipe responsável pelos trajetos de entrega."
    busca = ("funcionario__nome", "placa")
    select_related = ("funcionario",)
    colunas = (
        Coluna("Entregador", "funcionario__nome", "forte"),
        Coluna("Telefone", "funcionario__telefone"),
        Coluna("Veículo", "get_veiculo_display"),
        Coluna("Placa", lambda e: e.placa or "—"),
        Coluna("Entregas", lambda e: e.entregas.count()),
        Coluna("Ativo", "ativo", "bool"),
    )


class FaixaCrud(Crud):
    model = FaixaTaxaEntrega
    form_class = FaixaForm
    namespace = "entregas"
    nome = "faixa"
    prefixo = "taxas/"
    titulo = "Taxas de entrega"
    singular = "faixa de taxa"
    icone = "map-pin"
    descricao = "Valor cobrado conforme a distância do endereço."
    colunas = (
        Coluna("Até (km)", "distancia_maxima_km", "forte"),
        Coluna("Taxa", "valor", "moeda"),
    )


class EntregaCrud(Crud):
    model = Entrega
    namespace = "entregas"
    nome = "entrega"
    prefixo = ""
    titulo = "Entregas"
    singular = "entrega"
    icone = "bike"
    descricao = "Pedidos de delivery, responsáveis e situação do trajeto."
    busca = ("pedido__cliente__nome", "endereco__logradouro", "endereco__bairro", "entregador__funcionario__nome")
    select_related = ("pedido__cliente", "endereco", "entregador__funcionario")
    permite_criar = False
    permite_editar = False
    permite_excluir = False
    filtros = (Filtro("status", "Status", "status", lambda: StatusEntrega.choices),)
    colunas = (
        Coluna("Pedido", "pedido__codigo", "forte"),
        Coluna("Cliente", "pedido__cliente__nome"),
        Coluna("Endereço", "endereco"),
        Coluna("Taxa", "taxa", "moeda"),
        Coluna("Entregador", lambda e: e.entregador or "Não definido"),
        Coluna("Status", lambda e: (e.get_status_display(), tom(e.status)), "badge"),
    )

    @classmethod
    def link_detalhe(cls, entrega):
        return reverse("pedidos:pedido_detalhe", args=[entrega.pedido_id])

    @classmethod
    def consulta(cls, request):
        consulta = super().consulta(request)
        if perfis_do_usuario(request.user) == {perfis.ENTREGADOR}:
            funcionario = getattr(request.user, "funcionario", None)
            consulta = consulta.filter(entregador__funcionario=funcionario)
        return consulta


@require_POST
@permission_required("entregas.change_entrega", raise_exception=True)
def atribuir_entregador(request, pk):
    entrega = get_object_or_404(Entrega, pk=pk)
    form = DefinirEntregadorForm(request.POST)
    if not form.is_valid():
        messages.error(request, "Selecione um entregador válido.")
    else:
        try:
            definir_entregador(entrega, form.cleaned_data["entregador"])
        except ValidationError as erro:
            for mensagem in mensagens_de_erro(erro):
                messages.error(request, mensagem)
        else:
            messages.success(request, "Entregador definido.")
    voltar = request.POST.get("voltar", "")
    if url_has_allowed_host_and_scheme(voltar, allowed_hosts={request.get_host()}):
        return redirect(voltar)
    return redirect("entregas:entrega_lista")


@require_GET
@permission_required("entregas.view_faixataxaentrega", raise_exception=True)
@api_json
def api_taxa(request):
    distancia = decimal_ou_none(request.GET.get("distancia"))
    if distancia is None or distancia < 0:
        raise ValidationError("Informe uma distância válida.")
    taxa = taxa_por_distancia(distancia)
    if taxa is None:
        raise ValidationError("Distância fora das faixas cadastradas. Informe a taxa manualmente.")
    return JsonResponse({"taxa": str(taxa)})
