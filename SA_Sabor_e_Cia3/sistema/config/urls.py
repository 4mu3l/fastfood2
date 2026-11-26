from django.conf import settings
from django.urls import include, path, re_path
from django.views.static import serve

urlpatterns = [
    path("", include("apps.core.urls")),
    path("clientes/", include("apps.clientes.urls")),
    path("cardapio/", include("apps.cardapio.urls")),
    path("pedidos/", include("apps.pedidos.urls")),
    path("pagamentos/", include("apps.pagamentos.urls")),
    path("entregas/", include("apps.entregas.urls")),
    path("equipe/", include("apps.funcionarios.urls")),
    path("estoque/", include("apps.estoque.urls")),
    path("promocoes/", include("apps.promocoes.urls")),
    # Imagens do cardápio: servidas pelo Django para manter a implantação em
    # dois containers; o acesso exige login, como as demais rotas.
    re_path(r"^media/(?P<path>.*)$", serve, {"document_root": settings.MEDIA_ROOT}),
]

handler403 = "apps.core.views.erro_403"
handler404 = "apps.core.views.erro_404"
