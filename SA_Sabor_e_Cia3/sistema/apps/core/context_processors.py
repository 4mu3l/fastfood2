from django.urls import reverse

from .perfis import perfis_do_usuario

MENU = (
    ("Operação", (
        ("Dashboard", "layout-dashboard", "core:dashboard", "pedidos.ver_relatorios"),
        ("Novo pedido", "circle-plus", "pedidos:novo", "pedidos.add_pedido"),
        ("Acompanhamento", "columns-3", "pedidos:acompanhamento", "pedidos.view_pedido"),
        ("Pedidos", "receipt-text", "pedidos:pedido_lista", "pedidos.view_pedido"),
        ("Pagamentos", "wallet", "pagamentos:pagamento_lista", "pagamentos.view_pagamento"),
        ("Entregas", "bike", "entregas:entrega_lista", "entregas.view_entrega"),
    )),
    ("Cadastros", (
        ("Clientes", "users", "clientes:cliente_lista", "clientes.view_cliente"),
        ("Mesas", "armchair", "pedidos:mesa_lista", "pedidos.view_mesa"),
        ("Produtos", "sandwich", "cardapio:produto_lista", "cardapio.view_produto"),
        ("Categorias", "tags", "cardapio:categoria_lista", "cardapio.view_categoria"),
        ("Combos", "package", "cardapio:combo_lista", "cardapio.view_combo"),
        ("Variações", "sliders-horizontal", "cardapio:variacao_lista", "cardapio.view_variacao"),
        ("Adicionais", "badge-plus", "cardapio:adicional_lista", "cardapio.view_adicional"),
    )),
    ("Estoque", (
        ("Ingredientes", "carrot", "estoque:ingrediente_lista", "estoque.view_ingrediente"),
        ("Movimentações", "arrow-left-right", "estoque:movimentacao_lista", "estoque.view_movimentacaoestoque"),
        ("Fornecedores", "truck", "estoque:fornecedor_lista", "estoque.view_fornecedor"),
    )),
    ("Marketing", (
        ("Promoções", "percent", "promocoes:promocao_lista", "promocoes.view_promocao"),
        ("Cupons", "ticket-percent", "promocoes:cupom_lista", "promocoes.view_cupom"),
        ("Avaliações", "star", "pedidos:avaliacao_lista", "pedidos.view_avaliacao"),
    )),
    ("Equipe", (
        ("Funcionários", "id-card", "funcionarios:funcionario_lista", "funcionarios.view_funcionario"),
        ("Cargos", "briefcase", "funcionarios:cargo_lista", "funcionarios.view_cargo"),
        ("Entregadores", "bike", "entregas:entregador_lista", "entregas.view_entregador"),
        ("Taxas de entrega", "map-pin", "entregas:faixa_lista", "entregas.view_faixataxaentrega"),
    )),
    ("Gestão", (
        ("Relatórios", "chart-column", "core:relatorios", "pedidos.ver_relatorios"),
    )),
)


def navegacao(request):
    usuario = getattr(request, "user", None)
    if not usuario or not usuario.is_authenticated:
        return {}
    secoes, candidatos = [], []
    for titulo, itens in MENU:
        visiveis = []
        for rotulo, icone, rota, permissao in itens:
            if usuario.has_perm(permissao):
                item = {"rotulo": rotulo, "icone": icone, "url": reverse(rota), "ativo": False}
                visiveis.append(item)
                candidatos.append(item)
        if visiveis:
            secoes.append({"titulo": titulo, "itens": visiveis})
    correspondentes = [i for i in candidatos if request.path.startswith(i["url"])]
    if correspondentes:
        max(correspondentes, key=lambda i: len(i["url"]))["ativo"] = True
    funcionario = getattr(usuario, "funcionario", None)
    perfis = sorted(perfis_do_usuario(usuario))
    return {
        "menu": secoes,
        "nome_usuario": funcionario.nome if funcionario else (usuario.get_full_name() or usuario.username),
        "perfil_usuario": "Administrador" if usuario.is_superuser else (" · ".join(perfis) or "Sem perfil"),
    }
