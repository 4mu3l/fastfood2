from django.urls import path

from . import views

app_name = "pagamentos"

urlpatterns = [
    path("pedido/<int:pedido_id>/registrar/", views.registrar, name="registrar"),
    path("<int:pk>/estornar/", views.estornar, name="estornar"),
    *views.PagamentoCrud.urls(),
]
