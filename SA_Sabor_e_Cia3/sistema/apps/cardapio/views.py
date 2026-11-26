from django.core.exceptions import ValidationError

from apps.core.crud import Coluna, Crud, Filtro
from apps.promocoes.services import promocoes_vigentes

from .forms import (
    AdicionalForm, CategoriaForm, ComboForm, ComposicaoFormSet, ItemComboFormSet, ProdutoForm,
    TipoVariacaoForm, VariacaoForm,
)
from .models import Adicional, Categoria, Combo, Produto, TipoVariacao, Variacao


def _disponibilidade(valor):
    return ("Disponível", "green") if valor else ("Indisponível", "red")


class CardapioCrud(Crud):
    namespace = "cardapio"

    @classmethod
    def excluir(cls, request, objeto):
        if hasattr(objeto, "itens_pedido") and objeto.itens_pedido.exists():
            raise ValidationError("Este item já foi vendido. Marque-o como indisponível para preservar o histórico.")
        objeto.delete()


class CategoriaCrud(CardapioCrud):
    model = Categoria
    form_class = CategoriaForm
    nome = "categoria"
    prefixo = "categorias/"
    titulo = "Categorias"
    singular = "categoria"
    icone = "tags"
    descricao = "Organização do cardápio."
    busca = ("nome",)
    colunas = (
        Coluna("Categoria", "nome", "forte"),
        Coluna("Descrição", lambda c: c.descricao or "—"),
        Coluna("Ordem", "ordem"),
        Coluna("Produtos", lambda c: c.produtos.count()),
    )


class ProdutoCrud(CardapioCrud):
    model = Produto
    form_class = ProdutoForm
    nome = "produto"
    prefixo = "produtos/"
    titulo = "Produtos"
    singular = "produto"
    icone = "sandwich"
    descricao = "Itens do cardápio, preços, disponibilidade e composição."
    busca = ("nome", "descricao")
    select_related = ("categoria",)
    template_detalhe = "cardapio/produto_detalhe.html"
    formsets = (
        ("composicao", "Composição do produto", ComposicaoFormSet,
         "Quantidade na unidade de medida do ingrediente. Obrigatório ao menos um."),
    )
    filtros = (
        Filtro("categoria", "Categoria", "categoria_id", lambda: Categoria.objects.values_list("pk", "nome")),
        Filtro("disponivel", "Disponibilidade", "disponivel", lambda: [("1", "Disponíveis"), ("0", "Indisponíveis")]),
    )
    colunas = (
        Coluna("", "imagem", "imagem"),
        Coluna("Produto", "nome", "forte"),
        Coluna("Categoria", "categoria__nome"),
        Coluna("Preço-base", "preco_base", "moeda"),
        Coluna("Situação", lambda p: _disponibilidade(p.disponivel), "badge"),
    )

    @classmethod
    def contexto_detalhe(cls, request, produto):
        preco = promocoes_vigentes([produto.pk]).get(produto.pk)
        return {
            "composicao": produto.composicao.select_related("ingrediente"),
            "variacoes": produto.variacoes.select_related("tipo"),
            "adicionais_produto": produto.adicionais.all(),
            "combos": produto.combos.all(),
            "promocao_vigente": preco,
        }


class ComboCrud(CardapioCrud):
    model = Combo
    form_class = ComboForm
    nome = "combo"
    prefixo = "combos/"
    titulo = "Combos"
    singular = "combo"
    icone = "package"
    descricao = "Dois ou mais produtos vendidos juntos por preço promocional."
    busca = ("nome",)
    prefetch_related = ("itens__produto",)
    formsets = (
        ("itens", "Produtos do combo", ItemComboFormSet, "Selecione pelo menos dois produtos diferentes."),
    )
    colunas = (
        Coluna("Combo", "nome", "forte"),
        Coluna("Produtos", lambda c: ", ".join(str(i) for i in c.itens.all())),
        Coluna("Soma individual", "soma_individual", "moeda"),
        Coluna("Preço promocional", "preco_promocional", "moeda"),
        Coluna("Situação", lambda c: _disponibilidade(c.pode_ser_vendido), "badge"),
    )


class VariacaoCrud(CardapioCrud):
    model = Variacao
    form_class = VariacaoForm
    nome = "variacao"
    prefixo = "variacoes/"
    titulo = "Variações"
    singular = "variação"
    icone = "sliders-horizontal"
    descricao = "Opções como tamanho e ponto da carne, com alteração de preço."
    busca = ("nome", "produto__nome", "tipo__nome")
    select_related = ("produto", "tipo")
    filtros = (Filtro("tipo", "Tipo", "tipo_id", lambda: TipoVariacao.objects.values_list("pk", "nome")),)
    colunas = (
        Coluna("Produto", "produto__nome", "forte"),
        Coluna("Tipo", "tipo__nome"),
        Coluna("Opção", "nome"),
        Coluna("Alteração de preço", "ajuste_preco", "moeda"),
        Coluna("Ativa", "ativa", "bool"),
    )


class TipoVariacaoCrud(CardapioCrud):
    model = TipoVariacao
    form_class = TipoVariacaoForm
    nome = "tipovariacao"
    prefixo = "tipos-variacao/"
    titulo = "Tipos de variação"
    singular = "tipo de variação"
    icone = "sliders-horizontal"
    descricao = "Grupos de opções disponíveis para os produtos."
    busca = ("nome",)
    colunas = (Coluna("Tipo", "nome", "forte"), Coluna("Escolha obrigatória", "obrigatorio", "bool"))


class AdicionalCrud(CardapioCrud):
    model = Adicional
    form_class = AdicionalForm
    nome = "adicional"
    prefixo = "adicionais/"
    titulo = "Adicionais"
    singular = "adicional"
    icone = "badge-plus"
    descricao = "Extras opcionais escolhidos pelo cliente."
    busca = ("nome",)
    select_related = ("ingrediente",)
    colunas = (
        Coluna("Adicional", "nome", "forte"),
        Coluna("Preço", "preco", "moeda"),
        Coluna("Ingrediente", lambda a: a.ingrediente.nome if a.ingrediente_id else "—"),
        Coluna("Consumo", "quantidade_ingrediente", "quantidade"),
        Coluna("Ativo", "ativo", "bool"),
    )
