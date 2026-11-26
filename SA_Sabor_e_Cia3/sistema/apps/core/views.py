from datetime import date, timedelta

from django.contrib.auth.decorators import login_not_required, permission_required
from django.contrib.auth.signals import user_logged_in
from django.contrib.auth.views import LoginView
from django.db import connection
from django.dispatch import receiver
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.views.decorators.http import require_GET

from apps.estoque.services import consumo_estimado
from apps.funcionarios.services import sincronizar_perfis

from . import consultas
from .forms import LoginForm

class Entrar(LoginView):
    template_name = "auth/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True


@receiver(user_logged_in)
def atualizar_perfis_no_login(sender, user, **kwargs):
    funcionario = getattr(user, "funcionario", None)
    if funcionario:
        sincronizar_perfis(funcionario)


@require_GET
def inicio(request):
    usuario = request.user
    if usuario.has_perm("pedidos.ver_relatorios"):
        return redirect("core:dashboard")
    if usuario.has_perm("pedidos.add_pedido"):
        return redirect("pedidos:novo")
    if usuario.has_perm("estoque.view_ingrediente") or usuario.has_perm("pedidos.view_pedido"):
        return redirect("pedidos:acompanhamento")
    return render(request, "erros/sem_perfil.html", {"titulo_pagina": "Acesso pendente"})


def _periodo_da_requisicao(request, dias_padrao=30):
    hoje = timezone.localdate()
    fim = parse_date(request.GET.get("fim") or "") or hoje
    inicio_periodo = parse_date(request.GET.get("inicio") or "") or fim - timedelta(days=dias_padrao - 1)
    if inicio_periodo > fim:
        inicio_periodo, fim = fim, inicio_periodo
    return inicio_periodo, fim


@require_GET
@permission_required("pedidos.ver_relatorios", raise_exception=True)
def dashboard(request):
    hoje = timezone.localdate()
    return render(request, "dashboard/index.html", {
        "titulo_pagina": "Dashboard",
        "hoje": hoje,
        "kpi": consultas.indicadores_do_dia(),
        "alertas": consultas.ingredientes_em_alerta(),
        "ultimos": consultas.ultimos_pedidos(),
        "ranking": consultas.produtos_mais_vendidos(hoje - timedelta(days=29), hoje, 5),
    })


@require_GET
@permission_required("pedidos.ver_relatorios", raise_exception=True)
def api_graficos(request):
    try:
        dias = max(1, min(int(request.GET.get("dias", 7)), 90))
    except ValueError:
        dias = 7
    fim = timezone.localdate()
    inicio_periodo = fim - timedelta(days=dias - 1)
    return JsonResponse({
        "vendas": [
            {"dia": l["dia"].strftime("%d/%m"), "total": float(l["total"]), "pedidos": l["pedidos"]}
            for l in consultas.vendas_por_dia(inicio_periodo, fim)
        ],
        "produtos": [
            {"nome": l["nome"], "quantidade": l["quantidade"]}
            for l in consultas.produtos_mais_vendidos(inicio_periodo, fim, 6)
        ],
        "status": consultas.pedidos_por_status(inicio_periodo, fim),
    })


@require_GET
@permission_required("pedidos.ver_relatorios", raise_exception=True)
def relatorios(request):
    inicio_periodo, fim = _periodo_da_requisicao(request)
    hoje = timezone.localdate()
    try:
        ano, mes = map(int, request.GET.get("mes", "").split("-"))
        date(ano, mes, 1)
    except ValueError:
        ano, mes = hoje.year, hoje.month
    comissoes = consultas.comissoes_do_mes(ano, mes)
    return render(request, "dashboard/relatorios.html", {
        "titulo_pagina": "Relatórios",
        "inicio": inicio_periodo, "fim": fim, "mes": f"{ano:04d}-{mes:02d}",
        "resumo": consultas.resumo_periodo(inicio_periodo, fim),
        "ranking": consultas.produtos_mais_vendidos(inicio_periodo, fim, 20),
        "consumo": consumo_estimado(inicio_periodo, fim),
        "comissoes": comissoes,
        "total_comissoes": sum(l["comissao"] for l in comissoes),
    })


@login_not_required
@require_GET
def saude(request):
    """Verificação usada pelo healthcheck do Docker Compose."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:
        return JsonResponse({"status": "indisponivel"}, status=503)
    return JsonResponse({"status": "ok", "banco": connection.vendor})


def erro_403(request, exception=None):
    return render(request, "erros/403.html", {"titulo_pagina": "Acesso negado"}, status=403)


def erro_404(request, exception=None):
    return render(request, "erros/404.html", {"titulo_pagina": "Página não encontrada"}, status=404)
