from django.contrib.auth.views import LogoutView
from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("entrar/", views.Entrar.as_view(), name="login"),
    path("sair/", LogoutView.as_view(), name="logout"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("dashboard/api/graficos/", views.api_graficos, name="api_graficos"),
    path("relatorios/", views.relatorios, name="relatorios"),
    path("saude/", views.saude, name="saude"),
]
