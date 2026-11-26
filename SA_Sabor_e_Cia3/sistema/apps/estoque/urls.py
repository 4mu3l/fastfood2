from . import views

app_name = "estoque"

urlpatterns = [
    *views.IngredienteCrud.urls(),
    *views.FornecedorCrud.urls(),
    *views.MovimentacaoCrud.urls(),
]
