from . import views

app_name = "funcionarios"

urlpatterns = [
    *views.FuncionarioCrud.urls(),
    *views.CargoCrud.urls(),
]
