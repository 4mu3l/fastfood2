"""Telas do sistema. Cada classe ou função abaixo responde a uma ou mais páginas."""
from datetime import timedelta

from django.contrib import messages
from django.contrib.auth.mixins import UserPassesTestMixin
from django.contrib.auth.views import LoginView
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import Count, ProtectedError, Sum
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView

from . import forms
from .models import (
    Adicional, Cargo, Combo, Cupom, Entrega, FaixaTaxaEntrega, Funcionario, HistoricoStatus, Ingrediente,
    ItemPedido, Pedido, Produto, UtilizacaoCupom, Variacao,
)


# =====================================================================
# Perfis de acesso
# =====================================================================

def tem_perfil(usuario, *perfis):
    """O administrador (superusuário) pode tudo; os demais dependem do grupo."""
    return usuario.is_superuser or usuario.groups.filter(name__in=perfis).exists()


def exigir_perfil(request, *perfis):
    if not tem_perfil(request.user, *perfis):
        raise PermissionDenied


def dados_do_menu(request):
    """Informa aos templates quais perfis o usuário tem (para montar o menu)."""
    if not request.user.is_authenticated:
        return {}
    return {
        "eh_gerente": tem_perfil(request.user, "Gerente"),
        "eh_atendente": tem_perfil(request.user, "Gerente", "Atendente"),
        "eh_cozinha": tem_perfil(request.user, "Gerente", "Cozinheiro"),
        # Primeira parte do endereço da página, usada para destacar o item do menu.
        "secao": request.path.strip("/").split("/")[0],
    }


# Quem pode aplicar cada status.
QUEM_PODE = {
    "em_preparo": ["Gerente", "Cozinheiro"],
    "pronto": ["Gerente", "Cozinheiro"],
    "saiu_entrega": ["Gerente", "Atendente", "Entregador"],
    "entregue": ["Gerente", "Atendente", "Entregador"],
    "cancelado": ["Gerente", "Atendente"],
}


# =====================================================================
# Login, início e relatório
# =====================================================================

class Entrar(LoginView):
    template_name = "lanchonete/entrar.html"
    redirect_authenticated_user = True


def inicio(request):
    if not tem_perfil(request.user, "Gerente", "Atendente"):
        return redirect("acompanhamento")
    hoje = timezone.localdate()
    pedidos_hoje = Pedido.objects.filter(criado_em__date=hoje).exclude(status="cancelado")
    contexto = {
        "pedidos_hoje": pedidos_hoje.count(),
        "faturamento_hoje": pedidos_hoje.aggregate(soma=Sum("total"))["soma"] or 0,
        "em_andamento": Pedido.objects.exclude(status__in=["entregue", "cancelado"]).count(),
        "total_produtos": Produto.objects.count(),
        "estoque_baixo": [i for i in Ingrediente.objects.all() if i.estoque_baixo()],
        "ultimos_pedidos": Pedido.objects.select_related("cliente", "mesa")[:8],
    }
    return render(request, "lanchonete/inicio.html", contexto)


def mais_vendidos(inicio_periodo, fim_periodo, limite=10):
    """Quantidade vendida de cada produto no período (sem pedidos cancelados)."""
    return (
        ItemPedido.objects.filter(produto__isnull=False,
                                  pedido__criado_em__date__gte=inicio_periodo, pedido__criado_em__date__lte=fim_periodo)
        .exclude(pedido__status="cancelado")
        .values("produto__nome").annotate(quantidade=Sum("quantidade")).order_by("-quantidade")[:limite]
    )


def api_graficos(request):
    """Dados em JSON para os gráficos da página inicial (lidos pelo JavaScript com fetch)."""
    exigir_perfil(request, "Gerente", "Atendente")
    hoje = timezone.localdate()
    vendas = []
    for dias_atras in range(6, -1, -1):
        dia = hoje - timedelta(days=dias_atras)
        total = Pedido.objects.filter(criado_em__date=dia).exclude(status="cancelado").aggregate(soma=Sum("total"))["soma"]
        vendas.append({"dia": dia.strftime("%d/%m"), "total": float(total or 0)})
    produtos = [{"nome": l["produto__nome"], "quantidade": l["quantidade"]}
                for l in mais_vendidos(hoje - timedelta(days=6), hoje, 6)]
    status = [{"nome": nome, "quantidade": Pedido.objects.filter(status=valor).count()} for valor, nome in Pedido.STATUS]
    return JsonResponse({"vendas": vendas, "produtos": produtos, "status": status})


def relatorio(request):
    exigir_perfil(request, "Gerente")
    hoje = timezone.localdate()
    inicio_periodo = parse_date(request.GET.get("inicio", "")) or hoje - timedelta(days=29)
    fim_periodo = parse_date(request.GET.get("fim", "")) or hoje
    pedidos_periodo = Pedido.objects.filter(
        criado_em__date__gte=inicio_periodo, criado_em__date__lte=fim_periodo
    ).exclude(status="cancelado")

    # Consumo estimado: soma o consumo de ingredientes de cada pedido do período.
    consumo = {}
    for pedido in pedidos_periodo:
        for ingrediente, quantidade in pedido.consumo_de_ingredientes().items():
            consumo[ingrediente] = consumo.get(ingrediente, 0) + quantidade

    # Comissão: vendas do atendente × percentual do cargo Atendente.
    percentual = Cargo.objects.filter(nome="Atendente").values_list("percentual_comissao", flat=True).first() or 0
    por_atendente = pedidos_periodo.values("atendente__nome").annotate(pedidos=Count("id"), vendas=Sum("total"))
    comissoes = [{**linha, "comissao": linha["vendas"] * percentual / 100} for linha in por_atendente.order_by("-vendas")]

    return render(request, "lanchonete/relatorio.html", {
        "inicio": inicio_periodo, "fim": fim_periodo, "percentual": percentual,
        "mais_vendidos": mais_vendidos(inicio_periodo, fim_periodo, 20),
        "consumo": sorted(consumo.items(), key=lambda par: par[0].nome),
        "comissoes": comissoes,
    })


# =====================================================================
# Cadastros: telas genéricas do Django (listar, cadastrar, editar, excluir).
# Cada cadastro é ligado a elas no arquivo urls.py.
# =====================================================================

class PerfilMixin(UserPassesTestMixin):
    perfis = ["Gerente"]

    def test_func(self):
        return tem_perfil(self.request.user, *self.perfis)

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["nome"] = self.model._meta.verbose_name
        contexto["voltar"] = getattr(self, "success_url", None)
        return contexto


class Listar(PerfilMixin, ListView):
    paginate_by = 20

    def get_queryset(self):
        lista = super().get_queryset()
        busca = self.request.GET.get("busca")
        if busca:
            lista = lista.filter(nome__icontains=busca)
        return lista


class Detalhar(PerfilMixin, DetailView):
    pass


class FormularioMixin(PerfilMixin):
    """Usado por Criar e Editar: salva o formulário e, se houver, a lista interna junto."""
    template_name = "lanchonete/form.html"
    formset_class = None   # lista interna opcional (ex.: ingredientes do produto)
    titulo_lista = ""

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        if self.formset_class and "formset" not in contexto:
            contexto["formset"] = self.formset_class(instance=self.object)
        contexto["titulo_lista"] = self.titulo_lista
        return contexto

    def post(self, request, *args, **kwargs):
        self.object = self.get_object() if "pk" in kwargs else None
        form = self.get_form()
        formset = self.formset_class(request.POST, instance=form.instance) if self.formset_class else None
        if form.is_valid() and (formset is None or formset.is_valid()):
            with transaction.atomic():
                self.object = form.save()
                if formset:
                    formset.instance = self.object
                    formset.save()
                if isinstance(self.object, Funcionario):
                    forms.atualizar_grupos(self.object)
            messages.success(request, "Cadastro salvo com sucesso.")
            return redirect(self.success_url)
        return self.render_to_response(self.get_context_data(form=form, formset=formset))


class Criar(FormularioMixin, CreateView):
    pass


class Editar(FormularioMixin, UpdateView):
    pass


class Excluir(PerfilMixin, DeleteView):
    template_name = "lanchonete/excluir.html"

    def form_valid(self, form):
        try:
            resposta = super().form_valid(form)
        except ProtectedError:
            messages.error(self.request, "Não é possível excluir: este registro está ligado a outros dados.")
            return redirect(self.success_url)
        messages.success(self.request, "Registro excluído.")
        return resposta


# =====================================================================
# Pedidos
# =====================================================================

def pedidos(request):
    exigir_perfil(request, "Gerente", "Atendente")
    lista = Pedido.objects.select_related("cliente", "mesa", "atendente")
    status = request.GET.get("status")
    if status:
        lista = lista.filter(status=status)
    return render(request, "lanchonete/pedido_list.html", {
        "pedidos": lista[:100], "status_escolhido": status, "opcoes_status": Pedido.STATUS,
    })


def novo_pedido(request):
    exigir_perfil(request, "Gerente", "Atendente")
    pedido = Pedido()
    form = forms.PedidoForm(request.POST or None, instance=pedido,
                            initial={"atendente": Funcionario.objects.filter(usuario=request.user).first()})
    itens = forms.ItensFormSet(request.POST or None, instance=pedido, prefix="itens")
    pagamentos = forms.PagamentosFormSet(request.POST or None, instance=pedido, prefix="pagamentos")

    if request.method == "POST":
        if form.is_valid() and itens.is_valid() and pagamentos.is_valid():
            dados = form.cleaned_data
            # O total é sempre calculado aqui no servidor.
            subtotal = sum(f.instance.preco_unitario * f.cleaned_data["quantidade"]
                           for f in itens.forms if f.cleaned_data and not f.cleaned_data.get("DELETE"))
            desconto = dados["cupom_obj"].calcular_desconto(subtotal) if dados["cupom_obj"] else 0
            total = subtotal - desconto + dados["taxa"]
            pago = sum(p["valor"] for p in pagamentos.cleaned_data if p and not p.get("DELETE"))
            if pago != total:
                messages.error(request, f"Os pagamentos somam R$ {pago:.2f}, mas o total é R$ {total:.2f}.")
            else:
                with transaction.atomic():
                    pedido = form.save(commit=False)
                    pedido.total = total
                    pedido.save()
                    itens.instance = pedido
                    itens.save()
                    pagamentos.instance = pedido
                    pagamentos.save()
                    if pedido.modalidade == "delivery":
                        Entrega.objects.create(pedido=pedido, endereco=dados["endereco"], entregador=dados["entregador"],
                                               distancia_km=dados["distancia_km"] or 0, taxa=dados["taxa"])
                    if dados["cupom_obj"]:
                        UtilizacaoCupom.objects.create(pedido=pedido, cupom=dados["cupom_obj"], cliente=pedido.cliente,
                                                       valor_desconto=desconto)
                    HistoricoStatus.objects.create(pedido=pedido, status="recebido", usuario=request.user)
                messages.success(request, f"Pedido {pedido.id} registrado.")
                return redirect("pedido_detalhe", pk=pedido.pk)
        else:
            messages.error(request, "Revise os campos destacados.")
    return render(request, "lanchonete/pedido_form.html", {"form": form, "itens": itens, "pagamentos": pagamentos})


def api_precos(request):
    """Preços em JSON, usados pelo JavaScript para mostrar o total enquanto o pedido é montado."""
    hoje = timezone.localdate()
    return JsonResponse({
        "produtos": {p.id: float(p.preco_atual()) for p in Produto.objects.filter(disponivel=True)},
        "combos": {c.id: float(c.preco) for c in Combo.objects.filter(disponivel=True)},
        "variacoes": {v.id: float(v.acrescimo) for v in Variacao.objects.all()},
        "adicionais": {a.id: float(a.preco) for a in Adicional.objects.all()},
        "faixas": [[float(f.distancia_maxima_km), float(f.valor)] for f in FaixaTaxaEntrega.objects.all()],
        "cupons": {c.codigo: [c.tipo_desconto, float(c.valor)]
                   for c in Cupom.objects.filter(ativo=True, data_inicio__lte=hoje, data_fim__gte=hoje)},
    })


def pode_ver_pedido(usuario, pedido):
    if tem_perfil(usuario, "Gerente", "Atendente", "Cozinheiro"):
        return True
    # O entregador só vê os pedidos que ele entrega.
    entrega = getattr(pedido, "entrega", None)
    return bool(entrega and entrega.entregador.funcionario.usuario == usuario)


def pedido_detalhe(request, pk):
    pedido = get_object_or_404(Pedido, pk=pk)
    if not pode_ver_pedido(request.user, pedido):
        raise PermissionDenied
    proximos = [(valor, nome) for valor, nome in Pedido.STATUS
                if valor in pedido.proximos_status() and tem_perfil(request.user, *QUEM_PODE[valor])]
    pode_avaliar = pedido.status == "entregue" and not hasattr(pedido, "avaliacao")
    return render(request, "lanchonete/pedido_detalhe.html", {
        "pedido": pedido, "proximos": proximos,
        "form_avaliacao": forms.AvaliacaoForm() if pode_avaliar else None,
    })


@require_POST
def mudar_status(request, pk):
    pedido = get_object_or_404(Pedido, pk=pk)
    novo = request.POST.get("status")
    if novo not in QUEM_PODE or not tem_perfil(request.user, *QUEM_PODE[novo]) or not pode_ver_pedido(request.user, pedido):
        raise PermissionDenied
    try:
        pedido.mudar_status(novo, request.user)
        messages.success(request, f"Pedido {pedido.id}: {pedido.get_status_display()}.")
    except ValueError as erro:
        messages.error(request, str(erro))
    voltar = request.POST.get("voltar", "")
    if url_has_allowed_host_and_scheme(voltar, allowed_hosts={request.get_host()}):
        return redirect(voltar)
    return redirect("acompanhamento")


@require_POST
def avaliar(request, pk):
    exigir_perfil(request, "Gerente", "Atendente")
    pedido = get_object_or_404(Pedido, pk=pk, status="entregue")
    form = forms.AvaliacaoForm(request.POST)
    if hasattr(pedido, "avaliacao"):
        messages.error(request, "Este pedido já foi avaliado.")
    elif form.is_valid():
        avaliacao = form.save(commit=False)
        avaliacao.pedido = pedido
        avaliacao.save()
        messages.success(request, "Avaliação registrada.")
    return redirect("pedido_detalhe", pk=pk)


def acompanhamento(request):
    """Pedidos em andamento, separados por status (tela da cozinha e das entregas)."""
    em_andamento = Pedido.objects.exclude(status__in=["entregue", "cancelado"]).order_by("criado_em")
    if not tem_perfil(request.user, "Gerente", "Atendente", "Cozinheiro"):
        em_andamento = em_andamento.filter(entrega__entregador__funcionario__usuario=request.user)
    colunas = []
    for valor, nome in Pedido.STATUS[:4]:
        lista = []
        for pedido in em_andamento.filter(status=valor):
            botoes = [(v, n) for v, n in Pedido.STATUS
                      if v in pedido.proximos_status() and tem_perfil(request.user, *QUEM_PODE[v])]
            lista.append({"pedido": pedido, "botoes": botoes})
        colunas.append({"nome": nome, "pedidos": lista})
    return render(request, "lanchonete/acompanhamento.html", {"colunas": colunas})
