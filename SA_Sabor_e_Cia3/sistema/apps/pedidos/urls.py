from django.urls import path

from . import views

app_name = "pedidos"

urlpatterns = [
    path("novo/", views.novo_pedido, name="novo"),
    path("acompanhamento/", views.acompanhamento, name="acompanhamento"),
    path("api/catalogo/", views.api_catalogo, name="api_catalogo"),
    path("api/calcular/", views.api_calcular, name="api_calcular"),
    path("api/criar/", views.api_criar, name="api_criar"),
    path("api/quadro/", views.api_quadro, name="api_quadro"),
    path("api/<int:pk>/status/", views.api_status, name="api_status"),
    path("<int:pk>/avaliar/", views.avaliar, name="avaliar"),
    *views.PedidoCrud.urls(),
    *views.MesaCrud.urls(),
    *views.AvaliacaoCrud.urls(),
]
