from . import views

app_name = "cardapio"

urlpatterns = [
    *views.ProdutoCrud.urls(),
    *views.CategoriaCrud.urls(),
    *views.ComboCrud.urls(),
    *views.VariacaoCrud.urls(),
    *views.TipoVariacaoCrud.urls(),
    *views.AdicionalCrud.urls(),
]
