from django.urls import path

from . import views

app_name = "entregas"

urlpatterns = [
    path("api/taxa/", views.api_taxa, name="api_taxa"),
    path("<int:pk>/entregador/", views.atribuir_entregador, name="atribuir"),
    *views.EntregadorCrud.urls(),
    *views.FaixaCrud.urls(),
    *views.EntregaCrud.urls(),
]
