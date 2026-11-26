from apps.core.crud import Coluna, Crud, Filtro

from .forms import FornecedorForm, IngredienteForm, MovimentacaoForm
from .models import Fornecedor, Ingrediente, MovimentacaoEstoque, TipoMovimentacao
from .services import registrar_movimentacao


class FornecedorCrud(Crud):
    model = Fornecedor
    form_class = FornecedorForm
    namespace = "estoque"
    nome = "fornecedor"
    prefixo = "fornecedores/"
    titulo = "Fornecedores"
    singular = "fornecedor"
    icone = "truck"
    descricao = "Responsáveis pelo abastecimento dos ingredientes."
    busca = ("nome", "cnpj", "telefone")
    colunas = (
        Coluna("Fornecedor", "nome", "forte"),
        Coluna("CNPJ", lambda f: f.cnpj or "—"),
        Coluna("Telefone", "telefone"),
        Coluna("E-mail", lambda f: f.email or "—"),
        Coluna("Ingredientes", lambda f: f.ingredientes.count()),
    )


def _situacao_estoque(ingrediente):
    return ("Baixo", "red") if ingrediente.estoque_baixo else ("Normal", "green")


class IngredienteCrud(Crud):
    model = Ingrediente
    form_class = IngredienteForm
    namespace = "estoque"
    nome = "ingrediente"
    prefixo = "ingredientes/"
    titulo = "Ingredientes"
    singular = "ingrediente"
    icone = "carrot"
    descricao = "Saldo atual, unidade de medida e fornecedor de cada insumo."
    busca = ("nome", "fornecedor__nome")
    select_related = ("fornecedor",)
    template_detalhe = "estoque/ingrediente_detalhe.html"
    filtros = (
        Filtro("fornecedor", "Fornecedor", "fornecedor_id", lambda: Fornecedor.objects.values_list("pk", "nome")),
    )
    colunas = (
        Coluna("Ingrediente", "nome", "forte"),
        Coluna("Em estoque", "quantidade_estoque", "quantidade"),
        Coluna("Mínimo", "estoque_minimo", "quantidade"),
        Coluna("Unidade", "unidade"),
        Coluna("Fornecedor", "fornecedor__nome"),
        Coluna("Situação", _situacao_estoque, "badge"),
    )

    @classmethod
    def salvar(cls, request, form, formsets):
        novo = form.instance.pk is None
        inicial = form.cleaned_data.get("quantidade_estoque") or 0
        if novo:
            form.instance.quantidade_estoque = 0
        ingrediente = form.save()
        if novo and inicial > 0:
            registrar_movimentacao(
                ingrediente, TipoMovimentacao.ENTRADA, inicial, request.user, "Saldo inicial do cadastro"
            )
        return ingrediente

    @classmethod
    def contexto_detalhe(cls, request, ingrediente):
        return {
            "movimentacoes": ingrediente.movimentacoes.select_related("pedido", "usuario")[:30],
            "composicoes": ingrediente.composicoes.select_related("produto"),
        }


class MovimentacaoCrud(Crud):
    model = MovimentacaoEstoque
    form_class = MovimentacaoForm
    namespace = "estoque"
    nome = "movimentacao"
    prefixo = "movimentacoes/"
    titulo = "Movimentações de estoque"
    singular = "movimentação"
    icone = "arrow-left-right"
    descricao = "Histórico permanente de entradas, saídas e ajustes."
    busca = ("ingrediente__nome", "observacao")
    select_related = ("ingrediente", "usuario", "pedido")
    permite_editar = False
    permite_excluir = False
    filtros = (
        Filtro("tipo", "Tipo", "tipo", lambda: TipoMovimentacao.choices),
        Filtro("ingrediente", "Ingrediente", "ingrediente_id", lambda: Ingrediente.objects.values_list("pk", "nome")),
    )
    colunas = (
        Coluna("Data e hora", "criado_em", "datahora"),
        Coluna("Ingrediente", "ingrediente__nome", "forte"),
        Coluna("Tipo", lambda m: (m.get_tipo_display(), "red" if m.eh_saida else "green"), "badge"),
        Coluna("Quantidade", lambda m: f"{'−' if m.eh_saida else '+'} {m.quantidade.normalize():f} {m.ingrediente.unidade}"),
        Coluna("Saldo após", "saldo_apos", "quantidade"),
        Coluna("Pedido", lambda m: m.pedido.codigo if m.pedido_id else "—"),
        Coluna("Registrado por", lambda m: m.usuario.username if m.usuario_id else "Sistema"),
    )

    @classmethod
    def salvar(cls, request, form, formsets):
        dados = form.cleaned_data
        return registrar_movimentacao(
            dados["ingrediente"], dados["tipo"], dados["quantidade"], request.user, dados["observacao"]
        )
