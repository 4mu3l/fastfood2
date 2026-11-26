from django.contrib.auth.views import LogoutView
from django.urls import path, reverse_lazy

from . import forms, models, views
from .views import Criar, Detalhar, Editar, Excluir, Listar

GERENTE = ["Gerente"]
ATENDIMENTO = ["Gerente", "Atendente"]
COZINHA = ["Gerente", "Cozinheiro"]

urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("entrar/", views.Entrar.as_view(), name="entrar"),
    path("sair/", LogoutView.as_view(), name="sair"),
    path("relatorio/", views.relatorio, name="relatorio"),
    path("api/graficos/", views.api_graficos, name="api_graficos"),
    path("api/precos/", views.api_precos, name="api_precos"),

    # Pedidos
    path("pedidos/", views.pedidos, name="pedidos"),
    path("pedidos/novo/", views.novo_pedido, name="pedido_novo"),
    path("pedidos/<int:pk>/", views.pedido_detalhe, name="pedido_detalhe"),
    path("pedidos/<int:pk>/status/", views.mudar_status, name="mudar_status"),
    path("pedidos/<int:pk>/avaliar/", views.avaliar, name="avaliar"),
    path("acompanhamento/", views.acompanhamento, name="acompanhamento"),
    path("entregas/", Listar.as_view(model=models.Entrega, perfis=ATENDIMENTO), name="entregas"),
    path("avaliacoes/", Listar.as_view(model=models.Avaliacao, perfis=ATENDIMENTO), name="avaliacoes"),
]


def cadastro(rota, modelo, formulario, perfis=GERENTE, formset=None, titulo_lista="",
             quem_consulta=None, somente_incluir=False):
    """Cria as rotas de um cadastro: listar, cadastrar, editar e excluir.
    Exemplo: cadastro("mesas", ...) cria /mesas/, /mesas/novo/, /mesas/1/editar/ e /mesas/1/excluir/.
    quem_consulta: perfis que podem ver a lista (se for diferente de quem cadastra).
    somente_incluir: para históricos, que não podem ser editados nem excluídos."""
    voltar = reverse_lazy(rota)
    opcoes = {"model": modelo, "form_class": formulario, "success_url": voltar, "perfis": perfis,
              "formset_class": formset, "titulo_lista": titulo_lista}
    rotas = [
        path(f"{rota}/", Listar.as_view(model=modelo, perfis=quem_consulta or perfis), name=rota),
        path(f"{rota}/novo/", Criar.as_view(**opcoes), name=f"{rota}_novo"),
    ]
    if not somente_incluir:
        rotas += [
            path(f"{rota}/<int:pk>/editar/", Editar.as_view(**opcoes), name=f"{rota}_editar"),
            path(f"{rota}/<int:pk>/excluir/", Excluir.as_view(model=modelo, success_url=voltar, perfis=GERENTE),
                 name=f"{rota}_excluir"),
        ]
    return rotas


urlpatterns += [
    path("clientes/<int:pk>/", Detalhar.as_view(model=models.Cliente, perfis=ATENDIMENTO), name="cliente_detalhe"),
    *cadastro("clientes", models.Cliente, forms.ClienteForm, ATENDIMENTO, forms.EnderecosFormSet, "Endereços"),
    *cadastro("mesas", models.Mesa, forms.MesaForm),
    *cadastro("categorias", models.Categoria, forms.CategoriaForm),
    *cadastro("produtos", models.Produto, forms.ProdutoForm, formset=forms.ComposicaoFormSet,
              titulo_lista="Ingredientes do produto (receita)"),
    *cadastro("tipos-variacao", models.TipoVariacao, forms.TipoVariacaoForm),
    *cadastro("variacoes", models.Variacao, forms.VariacaoForm),
    *cadastro("adicionais", models.Adicional, forms.AdicionalForm),
    *cadastro("combos", models.Combo, forms.ComboForm, formset=forms.ItensComboFormSet,
              titulo_lista="Produtos do combo (pelo menos dois)"),
    *cadastro("ingredientes", models.Ingrediente, forms.IngredienteForm, quem_consulta=COZINHA),
    *cadastro("movimentacoes", models.MovimentacaoEstoque, forms.MovimentacaoForm, COZINHA, somente_incluir=True),
    *cadastro("fornecedores", models.Fornecedor, forms.FornecedorForm),
    *cadastro("funcionarios", models.Funcionario, forms.FuncionarioForm, formset=forms.CargosFormSet,
              titulo_lista="Cargos (um funcionário pode ter mais de um)"),
    *cadastro("cargos", models.Cargo, forms.CargoForm),
    *cadastro("entregadores", models.Entregador, forms.EntregadorForm),
    *cadastro("taxas", models.FaixaTaxaEntrega, forms.FaixaTaxaForm),
    *cadastro("promocoes", models.Promocao, forms.PromocaoForm, formset=forms.ProdutosPromocaoFormSet,
              titulo_lista="Produtos em promoção"),
    *cadastro("cupons", models.Cupom, forms.CupomForm),
]
