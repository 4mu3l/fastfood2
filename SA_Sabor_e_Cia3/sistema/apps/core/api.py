import json
from functools import wraps

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError
from django.http import JsonResponse


def api_json(view):
    """Traduz o corpo JSON e as falhas de negócio para respostas padronizadas."""

    @wraps(view)
    def interna(request, *args, **kwargs):
        request.dados = {}
        if request.method == "POST":
            try:
                request.dados = json.loads(request.body or "{}")
            except json.JSONDecodeError:
                return JsonResponse({"erros": ["Requisição inválida."]}, status=400)
            if not isinstance(request.dados, dict):
                return JsonResponse({"erros": ["Requisição inválida."]}, status=400)
        try:
            return view(request, *args, **kwargs)
        except ValidationError as erro:
            return JsonResponse({"erros": erro.messages}, status=400)
        except PermissionDenied as erro:
            return JsonResponse({"erros": [str(erro) or "Você não tem permissão para esta ação."]}, status=403)
        except IntegrityError:
            return JsonResponse(
                {"erros": ["A operação conflita com outro registro. Atualize a tela e tente novamente."]}, status=409
            )

    return interna
