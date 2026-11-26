from django.contrib.auth.models import Group
from django.utils import timezone


def sincronizar_perfis(funcionario) -> None:
    """Mantém os grupos do usuário iguais aos cargos exercidos hoje."""
    usuario = funcionario.usuario
    if usuario is None:
        return
    nomes = set()
    if funcionario.ativo:
        nomes = set(funcionario.cargos_vigentes(timezone.localdate()).values_list("perfil", flat=True))
    usuario.groups.set(Group.objects.filter(name__in=nomes))
    if usuario.is_active != funcionario.ativo:
        usuario.is_active = funcionario.ativo
        usuario.save(update_fields=["is_active"])
