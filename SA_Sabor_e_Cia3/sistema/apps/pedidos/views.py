from django.contrib import messages
from django.contrib.auth.decorators import permission_required
from django.core.exceptions import ValidationError
from django.db.models import Prefetch
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from apps.cardapio.models import Categoria, Combo, Produto, Variacao
from apps.core import perfis
from apps.core.api import api_json
from apps.core.crud import Coluna, Crud, Filtro, mensagens_de_erro
from apps.core.templatetags.sabor import tom
from apps.entregas.models import FaixaTaxaEntrega, StatusEntrega
from apps.entregas.services import entregadores_disponiveis
from apps.funcionarios.models import Funcionario
from apps.pagamentos.models import FormaPagamento
from apps.promocoes.services import promocoes_vigentes

from . import services
from .forms import MesaForm
from .models import (
    Avaliacao, ItemPedido, Mesa, Modalidade, Pedido, STATUS_EM_ANDAMENTO, StatusPedido, TipoAtendimento,
)


class MesaCrud(Crud):
    model = Mesa
    form_class = MesaForm
    namespace = "pedidos"
    nome = "mesa"
    prefixo = "mesas/"
    titulo = "Mesas"
    singular = "mesa"
    icone = "armchair"
    descricao = "Mesas do salão disponíveis para consumo no local."
    colunas = (
        Coluna("Mesa", "numero", "forte"),
        Coluna("Lugares", "capacidade"),
        Coluna("Pedidos em andamento", lambda m: m.pedidos.em_andamento().count()),
        Coluna("Ativa", "ativa", "bool"),
    )


class AvaliacaoCrud(Crud):
    model = Avaliacao
    namespace = "pedidos"
    nome = "avaliacao"
    prefixo = "avaliacoes/"
    titulo = "Avaliações"
    singular = "avaliação"
    icone = "star"
    descricao = "Opinião dos clientes sobre pedidos concluídos."
    busca = ("comentario", "pedido__cliente__nome")
    select_related = ("pedido__cliente",)
    permite_criar = False
    permite_editar = False
    permite_excluir = False
    colunas = (
        Coluna("Data", "criado_em", "datahora"),
        Coluna("Pedido", "pedido__codigo", "forte"),
        Coluna("Cliente", lambda a: a.pedido.cliente.nome if a.pedido.cliente_id else "Não identificado"),
        Coluna("Nota", lambda a: "★" * a.nota + "☆" * (5 - a.nota)),
        Coluna("Comentário", lambda a: a.comentario or "—"),
    )

    @classmethod
    def link_detalhe(cls, avaliacao):
        return reverse("pedidos:pedido_detalhe", args=[avaliacao.pedido_id])


class PedidoCrud(Crud):
    model = Pedido
    namespace = "pedidos"
    nome = "pedido"
    prefixo = "historico/"
    titulo = "Pedidos"
    singular = "pedido"
    icone = "receipt-text"
    descricao = "Consulta completa dos pedidos registrados."
    busca = ("cliente__nome", "cliente__telefone", "observacoes")
    url_novo = "pedidos:novo"
    permite_editar = False
    permite_excluir = False
    template_detalhe = "pedidos/detalhe.html"
    prefetch_related = ("pagamentos", "itens__variacoes", "itens__adicionais")
    filtros = (
        Filtro("status", "Status", "status", lambda: StatusPedido.choices),
        Filtro("modalidade", "Modalidade", "modalidade", lambda: Modalidade.choices),
        Filtro("tipo", "Atendimento", "tipo_atendimento", lambda: TipoAtendimento.choices),
    )
    colunas = (
        Coluna("Pedido", "codigo", "forte"),
        Coluna("Data e hora", "criado_em", "datahora"),
        Coluna("Cliente", lambda p: p.cliente.nome if p.cliente_id else "Não identificado"),
        Coluna("Atendimento", "get_tipo_atendimento_display"),
        Coluna("Modalidade", lambda p: f"{p.get_modalidade_display()}{f' · Mesa {p.mesa.numero}' if p.mesa_id else ''}"),
        Coluna("Total", "valor_total", "moeda"),
        Coluna("Pagamento", lambda p: (p.situacao_pagamento, tom(p.situacao_pagamento)), "badge"),
        Coluna("Status", lambda p: (p.get_status_display(), tom(p.status)), "badge"),
    )

    @classmethod
    def consulta(cls, request):
        return services.pedidos_visiveis(request.user).prefetch_related(*cls.prefetch_related)

    @classmethod
    def contexto_detalhe(cls, request, pedido):
        usuario = request.user
        itens = pedido.itens.select_related("produto", "combo", "promocao").prefetch_related(
            "variacoes__variacao__tipo", "adicionais__adicional", "combo__itens__produto"
        )
        entrega = getattr(pedido, "entrega", None)
        pode_atribuir = (
            entrega is not None and usuario.has_perm("entregas.change_entrega")
            and entrega.status in (StatusEntrega.AGUARDANDO, StatusEntrega.ATRIBUIDA)
        )
        return {
            "titulo_pagina": f"Pedido {pedido.codigo}",
            "itens": itens,
            "historico": pedido.historico.select_related("usuario"),
            "pagamentos": pedido.pagamentos.select_related("registrado_por"),
            "entrega": entrega,
            "entregadores": entregadores_disponiveis() if pode_atribuir else [],
            "pode_atribuir": pode_atribuir,
            "proximos_status": [
                {"valor": s, "rotulo": services.ROTULOS_ACAO[StatusPedido(s)]}
                for s in services.status_permitidos(pedido, usuario)
            ] if usuario.has_perm("pedidos.atualizar_status") else [],
            "formas_pagamento": FormaPagamento.choices,
            "pode_pagar": (
                usuario.has_perm("pagamentos.add_pagamento") and pedido.saldo_a_pagar > 0
                and pedido.status != StatusPedido.CANCELADO
            ),
            "pode_estornar": (
                usuario.has_perm("pagamentos.change_pagamento")
                and pedido.status not in (StatusPedido.CONCLUIDO, StatusPedido.CANCELADO)
            ),
            "pode_avaliar": usuario.has_perm("pedidos.add_avaliacao") and pedido.pode_ser_avaliado,
            "avaliacao": getattr(pedido, "avaliacao", None),
            "movimentos_estoque": pedido.movimentacoes_estoque.select_related("ingrediente"),
        }


@require_GET
@permission_required("pedidos.add_pedido", raise_exception=True)
def novo_pedido(request):
    funcionario = getattr(request.user, "funcionario", None)
    atendentes = Funcionario.objects.com_perfil_ativo(perfis.ATENDENTE)
    atendente_padrao = funcionario.pk if funcionario and funcionario.tem_perfil(perfis.ATENDENTE) else ""
    return render(request, "pedidos/novo.html", {
        "titulo_pagina": "Novo pedido",
        "tipos": TipoAtendimento.choices,
        "modalidades": Modalidade.choices,
        "mesas": Mesa.objects.filter(ativa=True),
        "atendentes": atendentes,
        "atendente_padrao": atendente_padrao,
        "entregadores": entregadores_disponiveis(),
        "formas_pagamento": FormaPagamento.choices,
        "tem_faixas": FaixaTaxaEntrega.objects.exists(),
    })


def _url_imagem(campo):
    return campo.url if campo else None


@require_GET
@permission_required("pedidos.add_pedido", raise_exception=True)
def api_catalogo(request):
    produtos = list(
        Produto.objects.filter(disponivel=True).select_related("categoria").prefetch_related(
            Prefetch("variacoes", Variacao.objects.filter(ativa=True).select_related("tipo")), "adicionais",
        )
    )
    vigentes = promocoes_vigentes([p.pk for p in produtos])
    dados_produtos = []
    for produto in produtos:
        preco, promocao = vigentes.get(produto.pk, (produto.preco_base, None))
        grupos = {}
        for variacao in produto.variacoes.all():
            grupo = grupos.setdefault(variacao.tipo_id, {
                "id": variacao.tipo_id, "nome": variacao.tipo.nome,
                "obrigatorio": variacao.tipo.obrigatorio, "opcoes": [],
            })
            grupo["opcoes"].append({"id": variacao.pk, "nome": variacao.nome, "ajuste": str(variacao.ajuste_preco)})
        dados_produtos.append({
            "id": produto.pk, "nome": produto.nome, "descricao": produto.descricao,
            "categoria": produto.categoria_id, "preco": str(preco), "preco_base": str(produto.preco_base),
            "promocao": promocao.nome if promocao else None, "imagem": _url_imagem(produto.imagem),
            "grupos": list(grupos.values()),
            "adicionais": [
                {"id": a.pk, "nome": a.nome, "preco": str(a.preco)} for a in produto.adicionais.all() if a.ativo
            ],
        })
    combos = [
        {
            "id": c.pk, "nome": c.nome, "descricao": c.descricao, "preco": str(c.preco_promocional),
            "imagem": _url_imagem(c.imagem), "itens": [str(i) for i in c.itens.all()],
        }
        for c in Combo.objects.filter(disponivel=True).prefetch_related("itens__produto") if c.pode_ser_vendido
    ]
    return JsonResponse({
        "categorias": [{"id": c.pk, "nome": c.nome} for c in Categoria.objects.all()],
        "produtos": dados_produtos, "combos": combos,
    })


@require_POST
@permission_required("pedidos.add_pedido", raise_exception=True)
@api_json
def api_calcular(request):
    return JsonResponse(services.calcular_resumo(request.dados).como_dict())


@require_POST
@permission_required("pedidos.add_pedido", raise_exception=True)
@api_json
def api_criar(request):
    pedido = services.criar_pedido(request.dados, request.user)
    messages.success(request, f"Pedido {pedido.codigo} registrado.")
    return JsonResponse(
        {"id": pedido.pk, "codigo": pedido.codigo, "url": reverse("pedidos:pedido_detalhe", args=[pedido.pk])},
        status=201,
    )


def _cartao(pedido, usuario):
    itens = []
    for item in pedido.itens.all():
        extras = [v.variacao.nome for v in item.variacoes.all()]
        extras += [f"+ {a.adicional.nome}" for a in item.adicionais.all()]
        itens.append({
            "nome": item.nome, "quantidade": item.quantidade, "extras": extras, "observacao": item.observacao,
        })
    entrega = getattr(pedido, "entrega", None)
    agora = timezone.now()
    return {
        "id": pedido.pk, "codigo": pedido.codigo, "status": pedido.status,
        "url": reverse("pedidos:pedido_detalhe", args=[pedido.pk]),
        "modalidade": pedido.get_modalidade_display(),
        "destino": (
            f"Mesa {pedido.mesa.numero}" if pedido.mesa_id
            else (pedido.cliente.nome if pedido.cliente_id else "Balcão")
        ),
        "minutos": int((agora - pedido.criado_em).total_seconds() // 60),
        "itens": itens,
        "observacoes": pedido.observacoes,
        "entregador": str(entrega.entregador) if entrega and entrega.entregador_id else None,
        "pagamento": pedido.situacao_pagamento,
        "acoes": [
            {"status": s, "rotulo": services.ROTULOS_ACAO[StatusPedido(s)]}
            for s in services.status_permitidos(pedido, usuario)
        ],
    }


@require_GET
@permission_required("pedidos.view_pedido", raise_exception=True)
def acompanhamento(request):
    colunas = [{"status": s.value, "rotulo": s.label} for s in STATUS_EM_ANDAMENTO]
    return render(request, "pedidos/acompanhamento.html", {
        "titulo_pagina": "Acompanhamento de pedidos", "colunas": colunas,
    })


@require_GET
@permission_required("pedidos.view_pedido", raise_exception=True)
def api_quadro(request):
    pedidos = (
        services.pedidos_visiveis(request.user).em_andamento().order_by("criado_em")
        .prefetch_related(
            Prefetch("itens", ItemPedido.objects.select_related("produto", "combo")),
            "itens__variacoes__variacao", "itens__adicionais__adicional", "pagamentos",
        )
    )
    return JsonResponse({"pedidos": [_cartao(p, request.user) for p in pedidos]})


@require_POST
@permission_required("pedidos.atualizar_status", raise_exception=True)
@api_json
def api_status(request, pk):
    pedido = get_object_or_404(services.pedidos_visiveis(request.user), pk=pk)
    pedido = services.alterar_status(
        pedido, request.dados.get("status"), request.user, str(request.dados.get("observacao") or "")
    )
    return JsonResponse({"id": pedido.pk, "status": pedido.status, "rotulo": pedido.get_status_display()})


@require_POST
@permission_required("pedidos.add_avaliacao", raise_exception=True)
def avaliar(request, pk):
    pedido = get_object_or_404(Pedido, pk=pk)
    try:
        services.avaliar_pedido(pedido, request.POST.get("nota"), request.POST.get("comentario"))
    except ValidationError as erro:
        for mensagem in mensagens_de_erro(erro):
            messages.error(request, mensagem)
    else:
        messages.success(request, "Avaliação registrada.")
    return redirect("pedidos:pedido_detalhe", pk=pk)
