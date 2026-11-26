from django.contrib import messages
from django.contrib.auth.decorators import permission_required
from django.core.exceptions import ValidationError
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.core.crud import Coluna, Crud
from apps.core.templatetags.sabor import tom

from .forms import CupomForm, PromocaoForm, PromocaoProdutoFormSet
from .models import Cupom, Promocao, TipoDesconto


def _desconto_cupom(cupom):
    if cupom.tipo_desconto == TipoDesconto.PERCENTUAL:
        return f"{cupom.valor.normalize():f} %".replace(".", ",")
    return f"R$ {cupom.valor:.2f}".replace(".", ",")


class CupomCrud(Crud):
    model = Cupom
    form_class = CupomForm
    namespace = "promocoes"
    nome = "cupom"
    prefixo = "cupons/"
    titulo = "Cupons"
    singular = "cupom"
    icone = "ticket-percent"
    descricao = "Descontos com validade, limitados a um uso por cliente."
    busca = ("codigo",)
    colunas = (
        Coluna("Código", "codigo", "forte"),
        Coluna("Desconto", _desconto_cupom),
        Coluna("Início", "data_inicio", "datahora"),
        Coluna("Término", "data_fim", "datahora"),
        Coluna("Usos", lambda c: c.utilizacoes.filter(estornado_em__isnull=True).count()),
        Coluna("Situação", lambda c: (c.situacao, tom(c.situacao)), "badge"),
    )

    @classmethod
    def excluir(cls, request, cupom):
        if cupom.utilizacoes.exists():
            raise ValidationError("Este cupom já foi utilizado. Desative-o para preservar o histórico.")
        cupom.delete()


class PromocaoCrud(Crud):
    model = Promocao
    form_class = PromocaoForm
    namespace = "promocoes"
    nome = "promocao"
    prefixo = ""
    titulo = "Promoções"
    singular = "promoção"
    icone = "percent"
    descricao = "Campanhas sazonais. As encerradas permanecem no histórico."
    busca = ("nome", "descricao", "itens__produto__nome")
    prefetch_related = ("itens__produto",)
    template_detalhe = "promocoes/detalhe.html"
    formsets = (
        ("itens", "Produtos participantes", PromocaoProdutoFormSet,
         "Para cada produto, informe o preço promocional ou o percentual de desconto."),
    )
    colunas = (
        Coluna("Promoção", "nome", "forte"),
        Coluna("Produtos", lambda p: ", ".join(i.produto.nome for i in p.itens.all())),
        Coluna("Início", "data_inicio", "datahora"),
        Coluna("Término", "data_fim", "datahora"),
        Coluna("Situação", lambda p: (p.situacao, tom(p.situacao)), "badge"),
    )

    @classmethod
    def pode_editar(cls, promocao):
        return promocao.situacao != "Encerrada"

    @classmethod
    def pode_excluir(cls, promocao):
        return promocao.situacao == "Agendada"

    @classmethod
    def excluir(cls, request, promocao):
        if not cls.pode_excluir(promocao) or promocao.itens_vendidos.exists():
            raise ValidationError("Promoções iniciadas ou encerradas ficam no histórico e não podem ser excluídas.")
        promocao.delete()

    @classmethod
    def contexto_detalhe(cls, request, promocao):
        return {
            "itens": promocao.itens.select_related("produto"),
            "vendidos": promocao.itens_vendidos.count(),
            "pode_encerrar": promocao.situacao == "Vigente" and request.user.has_perm("promocoes.change_promocao"),
        }


@require_POST
@permission_required("promocoes.change_promocao", raise_exception=True)
def encerrar_promocao(request, pk):
    promocao = get_object_or_404(Promocao, pk=pk)
    if promocao.situacao != "Vigente":
        messages.error(request, "Somente promoções vigentes podem ser encerradas.")
    else:
        promocao.data_fim = timezone.now()
        promocao.save(update_fields=["data_fim"])
        messages.success(request, "Promoção encerrada e mantida no histórico.")
    return redirect("promocoes:promocao_detalhe", pk=pk)