from django.urls import path

from . import views

app_name = "promocoes"

urlpatterns = [
    *views.CupomCrud.urls(),
    path("<int:pk>/encerrar/", views.encerrar_promocao, name="promocao_encerrar"),
    *views.PromocaoCrud.urls(),
]
