"""Perfis de acesso, implementados com grupos e permissões nativos do Django."""

GERENTE = "Gerente"
ATENDENTE = "Atendente"
COZINHEIRO = "Cozinheiro"
ENTREGADOR = "Entregador"
TODOS_PERFIS = (GERENTE, ATENDENTE, COZINHEIRO, ENTREGADOR)

APPS_DO_SISTEMA = (
    "clientes", "cardapio", "estoque", "funcionarios",
    "promocoes", "pedidos", "pagamentos", "entregas",
)

PERMISSOES = {
    ATENDENTE: [
        "clientes.view_cliente", "clientes.add_cliente", "clientes.change_cliente",
        "clientes.view_endereco", "clientes.add_endereco", "clientes.change_endereco",
        "cardapio.view_categoria", "cardapio.view_produto", "cardapio.view_combo",
        "cardapio.view_variacao", "cardapio.view_adicional", "cardapio.view_tipovariacao",
        "pedidos.view_pedido", "pedidos.add_pedido", "pedidos.atualizar_status",
        "pedidos.view_mesa", "pedidos.view_avaliacao", "pedidos.add_avaliacao",
        "pagamentos.view_pagamento", "pagamentos.add_pagamento",
        "entregas.view_entrega", "entregas.change_entrega", "entregas.view_entregador",
        "entregas.view_faixataxaentrega",
        "promocoes.view_cupom", "promocoes.view_promocao",
    ],
    COZINHEIRO: [
        "cardapio.view_categoria", "cardapio.view_produto", "cardapio.view_combo",
        "cardapio.view_variacao", "cardapio.view_adicional", "cardapio.view_tipovariacao",
        "pedidos.view_pedido", "pedidos.atualizar_status",
        "estoque.view_ingrediente", "estoque.view_fornecedor",
        "estoque.view_movimentacaoestoque", "estoque.add_movimentacaoestoque",
    ],
    ENTREGADOR: [
        "pedidos.view_pedido", "pedidos.atualizar_status",
        "entregas.view_entrega", "pagamentos.add_pagamento",
    ],
}


def sincronizar_grupos(sender=None, **kwargs):
    """Cria os grupos e reaplica as permissões. É seguro repetir."""
    from django.contrib.auth.models import Group, Permission

    gerente, _ = Group.objects.get_or_create(name=GERENTE)
    gerente.permissions.set(Permission.objects.filter(content_type__app_label__in=APPS_DO_SISTEMA))
    for perfil, codigos in PERMISSOES.items():
        grupo, _ = Group.objects.get_or_create(name=perfil)
        permissoes = []
        for codigo in codigos:
            app, nome = codigo.split(".")
            permissoes.extend(Permission.objects.filter(content_type__app_label=app, codename=nome))
        grupo.permissions.set(permissoes)


def perfis_do_usuario(usuario) -> set[str]:
    if not usuario or not usuario.is_authenticated:
        return set()
    if usuario.is_superuser:
        return set(TODOS_PERFIS)
    return set(usuario.groups.values_list("name", flat=True))
