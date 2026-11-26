from django.urls import path

from . import views

app_name = "clientes"

urlpatterns = [
    path("api/buscar/", views.api_buscar, name="api_buscar"),
    path("api/cadastro-rapido/", views.api_cadastro_rapido, name="api_cadastro_rapido"),
    *views.ClienteCrud.urls(),
]
