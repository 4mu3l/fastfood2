"""Regras de negócio de pedidos. Toda escrita passa por transaction.atomic()."""
from dataclasses import dataclass, field
from decimal import Decimal

from django.core.exceptions import ObjectDoesNotExist, PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.cardapio.models import Adicional, Combo, Produto, Variacao
from apps.clientes.models import Cliente, Endereco
from apps.core import perfis
from apps.core.perfis import perfis_do_usuario
from apps.core.utils import decimal_ou_none, dinheiro, formatar_brl
from apps.entregas.models import Entrega, Entregador, StatusEntrega
from apps.entregas.services import sincronizar_com_pedido, taxa_por_distancia, validar_entregador
from apps.estoque.services import (
    LinhaConsumo, baixar_estoque_do_pedido, calcular_necessidades, faltas_de_estoque,
)
from apps.funcionarios.models import Funcionario
from apps.pagamentos.models import Pagamento
from apps.pagamentos.services import normalizar_pagamentos, registrar_pagamentos, total_pago
from apps.promocoes.models import Cupom, UtilizacaoCupom
from apps.promocoes.services import promocoes_vigentes

from .models import (
    Avaliacao, HistoricoStatus, ItemPedido, ItemPedidoAdicional, ItemPedidoVariacao, Mesa, Modalidade,
    Pedido, StatusPedido as S, TipoAtendimento,
)

QUANTIDADE_MAXIMA = 99

TRANSICOES = {
    S.RECEBIDO: {S.EM_PREPARO, S.CANCELADO},
    S.EM_PREPARO: {S.PRONTO, S.CANCELADO},
    S.PRONTO: {S.SAIU_ENTREGA, S.CONCLUIDO, S.CANCELADO},
    S.SAIU_ENTREGA: {S.CONCLUIDO, S.CANCELADO},
    S.CONCLUIDO: set(),
    S.CANCELADO: set(),
}

PERFIS_POR_STATUS = {
    S.EM_PREPARO: {perfis.GERENTE, perfis.COZINHEIRO},
    S.PRONTO: {perfis.GERENTE, perfis.COZINHEIRO},
    S.SAIU_ENTREGA: {perfis.GERENTE, perfis.ATENDENTE, perfis.ENTREGADOR},
    S.CONCLUIDO: {perfis.GERENTE, perfis.ATENDENTE, perfis.ENTREGADOR},
    S.CANCELADO: {perfis.GERENTE, perfis.ATENDENTE},
}


ROTULOS_ACAO = {
    S.EM_PREPARO: "Iniciar preparo",
    S.PRONTO: "Marcar como pronto",
    S.SAIU_ENTREGA: "Saiu para entrega",
    S.CONCLUIDO: "Concluir pedido",
    S.CANCELADO: "Cancelar",
}


@dataclass
class ItemCalculado:
    produto: Produto | None
    combo: Combo | None
    quantidade: int
    preco_base: Decimal
    promocao: object = None
    variacoes: list = field(default_factory=list)
    adicionais: list = field(default_factory=list)  # (adicional, quantidade)
    observacao: str = ""

    @property
    def nome(self):
        return self.produto.nome if self.produto else self.combo.nome

    @property
    def preco_unitario(self):
        return (
            self.preco_base
            + sum((v.ajuste_preco for v in self.variacoes), Decimal("0"))
            + sum((a.preco * q for a, q in self.adicionais), Decimal("0"))
        )

    @property
    def subtotal(self):
        return dinheiro(self.preco_unitario * self.quantidade)


@dataclass
class Resumo:
    itens: list
    subtotal: Decimal
    desconto: Decimal
    taxa_entrega: Decimal
    total: Decimal
    cupom: Cupom | None = None

    def como_dict(self):
        return {
            "itens": [
                {"nome": i.nome, "quantidade": i.quantidade, "preco_unitario": str(dinheiro(i.preco_unitario)),
                 "subtotal": str(i.subtotal), "promocao": i.promocao.nome if i.promocao else None}
                for i in self.itens
            ],
            "subtotal": str(self.subtotal), "desconto": str(self.desconto),
            "taxa_entrega": str(self.taxa_entrega), "total": str(self.total),
            "cupom": self.cupom.codigo if self.cupom else None,
        }


def _inteiro(valor, descricao):
    if valor in (None, ""):
        return None
    try:
        return int(valor)
    except (TypeError, ValueError):
        raise ValidationError(f"{descricao} inválido.")


def _buscar(modelo, pk, mensagem, **filtros):
    try:
        return modelo.objects.get(pk=pk, **filtros)
    except ObjectDoesNotExist:
        raise ValidationError(mensagem)


def _interpretar_itens(dados_itens) -> list[ItemCalculado]:
    if not isinstance(dados_itens, list) or not dados_itens:
        raise ValidationError("O pedido precisa ter pelo menos um item.")
    produto_ids = [_inteiro(d.get("produto"), "Produto") for d in dados_itens if isinstance(d, dict) and d.get("produto")]
    vigentes = promocoes_vigentes(produto_ids)
    return [_interpretar_item(dados, vigentes) for dados in dados_itens]


def _interpretar_item(dados, vigentes) -> ItemCalculado:
    if not isinstance(dados, dict):
        raise ValidationError("Item do pedido inválido.")
    produto_id = _inteiro(dados.get("produto"), "Produto")
    combo_id = _inteiro(dados.get("combo"), "Combo")
    quantidade = _inteiro(dados.get("quantidade"), "Quantidade")
    if bool(produto_id) == bool(combo_id):
        raise ValidationError("Cada item deve ser um produto ou um combo.")
    if quantidade is None or not 1 <= quantidade <= QUANTIDADE_MAXIMA:
        raise ValidationError(f"A quantidade deve estar entre 1 e {QUANTIDADE_MAXIMA}.")
    observacao = str(dados.get("observacao") or "").strip()[:255]

    if combo_id:
        combo = _buscar(Combo, combo_id, "Combo não encontrado.")
        if not combo.pode_ser_vendido:
            raise ValidationError(f"O combo {combo.nome} está indisponível.")
        if dados.get("variacoes") or dados.get("adicionais"):
            raise ValidationError("Variações e adicionais se aplicam somente a produtos.")
        return ItemCalculado(None, combo, quantidade, combo.preco_promocional, observacao=observacao)

    produto = _buscar(Produto, produto_id, "Produto não encontrado.")
    if not produto.disponivel:
        raise ValidationError(f"O produto {produto.nome} está indisponível.")
    preco, promocao = vigentes.get(produto.pk, (produto.preco_base, None))
    return ItemCalculado(
        produto, None, quantidade, preco, promocao,
        _interpretar_variacoes(produto, dados.get("variacoes") or []),
        _interpretar_adicionais(produto, dados.get("adicionais") or []),
        observacao,
    )


def _interpretar_variacoes(produto, ids) -> list[Variacao]:
    ids = [_inteiro(v, "Variação") for v in ids]
    disponiveis = list(produto.variacoes.filter(ativa=True).select_related("tipo"))
    por_id = {v.pk: v for v in disponiveis}
    escolhidas, tipos = [], set()
    for variacao_id in ids:
        variacao = por_id.get(variacao_id)
        if variacao is None:
            raise ValidationError(f"Variação inválida para {produto.nome}.")
        if variacao.tipo_id in tipos:
            raise ValidationError(f"Escolha apenas uma opção de {variacao.tipo.nome} para {produto.nome}.")
        tipos.add(variacao.tipo_id)
        escolhidas.append(variacao)
    for variacao in disponiveis:
        if variacao.tipo.obrigatorio and variacao.tipo_id not in tipos:
            raise ValidationError(f"Escolha {variacao.tipo.nome} para {produto.nome}.")
    return escolhidas


def _interpretar_adicionais(produto, dados) -> list:
    aceitos = {a.pk: a for a in produto.adicionais.filter(ativo=True)}
    escolhidos, vistos = [], set()
    for dado in dados:
        if not isinstance(dado, dict):
            raise ValidationError("Adicional inválido.")
        adicional_id = _inteiro(dado.get("id"), "Adicional")
        quantidade = _inteiro(dado.get("quantidade", 1), "Quantidade do adicional")
        adicional = aceitos.get(adicional_id)
        if adicional is None or adicional_id in vistos:
            raise ValidationError(f"Adicional inválido para {produto.nome}.")
        if quantidade is None or not 1 <= quantidade <= 10:
            raise ValidationError("A quantidade do adicional deve estar entre 1 e 10.")
        vistos.add(adicional_id)
        escolhidos.append((adicional, quantidade))
    return escolhidos


def _taxa_informada(dados_entrega) -> Decimal:
    taxa = decimal_ou_none(dados_entrega.get("taxa"))
    distancia = decimal_ou_none(dados_entrega.get("distancia_km"))
    if taxa is None:
        taxa = taxa_por_distancia(distancia)
    if taxa is None:
        raise ValidationError("Informe a taxa de entrega ou uma distância atendida pelas faixas cadastradas.")
    if taxa < 0:
        raise ValidationError("A taxa de entrega não pode ser negativa.")
    return dinheiro(taxa)


def _validar_cupom(codigo, cliente_id, subtotal, bloquear=False):
    cupons = Cupom.objects.select_for_update() if bloquear else Cupom.objects
    cupom = cupons.filter(codigo=str(codigo).strip().upper()).first()
    if cupom is None:
        raise ValidationError("Cupom não encontrado.")
    if not cupom.vigente():
        raise ValidationError(f"O cupom {cupom.codigo} está inativo ou fora da validade.")
    if not cliente_id:
        raise ValidationError("Identifique o cliente para usar um cupom.")
    if UtilizacaoCupom.objects.filter(cupom=cupom, cliente_id=cliente_id, estornado_em__isnull=True).exists():
        raise ValidationError(f"Este cliente já utilizou o cupom {cupom.codigo}.")
    return cupom, cupom.calcular_desconto(subtotal)


def calcular_resumo(dados, bloquear_cupom=False) -> Resumo:
    """Calcula os valores no servidor. O navegador nunca define preços."""
    itens = _interpretar_itens(dados.get("itens"))
    subtotal = sum((i.subtotal for i in itens), Decimal("0.00"))
    taxa = Decimal("0.00")
    if dados.get("modalidade") == Modalidade.DELIVERY:
        entrega = dados.get("entrega") or {}
        if entrega.get("taxa") not in (None, "") or entrega.get("distancia_km") not in (None, ""):
            taxa = _taxa_informada(entrega)
    cupom, desconto = None, Decimal("0.00")
    if dados.get("cupom"):
        cliente_id = _inteiro(dados.get("cliente"), "Cliente")
        cupom, desconto = _validar_cupom(dados["cupom"], cliente_id, subtotal, bloquear_cupom)
    return Resumo(itens, subtotal, desconto, taxa, dinheiro(subtotal - desconto + taxa), cupom)


def _validar_cabecalho(dados):
    tipo, modalidade = dados.get("tipo_atendimento"), dados.get("modalidade")
    if tipo not in TipoAtendimento.values:
        raise ValidationError("Selecione o tipo de atendimento.")
    if modalidade not in Modalidade.values:
        raise ValidationError("Selecione a modalidade.")
    if modalidade == Modalidade.LOCAL and tipo != TipoAtendimento.BALCAO:
        raise ValidationError("Consumo no local é exclusivo do atendimento no balcão.")

    cliente_id = _inteiro(dados.get("cliente"), "Cliente")
    cliente = _buscar(Cliente, cliente_id, "Cliente não encontrado.") if cliente_id else None
    if cliente is None and (modalidade == Modalidade.DELIVERY or tipo == TipoAtendimento.APLICATIVO):
        raise ValidationError("Pedidos por aplicativo ou delivery exigem cliente cadastrado.")

    mesa = None
    if modalidade == Modalidade.LOCAL:
        mesa_id = _inteiro(dados.get("mesa"), "Mesa")
        if not mesa_id:
            raise ValidationError("Consumo no local exige uma mesa.")
        mesa = _buscar(Mesa, mesa_id, "Mesa não encontrada ou inativa.", ativa=True)

    atendente_id = _inteiro(dados.get("atendente"), "Atendente")
    if not atendente_id:
        raise ValidationError("Informe o atendente responsável.")
    atendente = _buscar(Funcionario, atendente_id, "Atendente não encontrado.")
    if not atendente.tem_perfil(perfis.ATENDENTE):
        raise ValidationError(f"{atendente.nome} não exerce a função de atendente.")
    return tipo, modalidade, cliente, mesa, atendente


def _validar_entrega(dados, cliente):
    bruto = dados.get("entrega") or {}
    endereco_id = _inteiro(bruto.get("endereco"), "Endereço")
    if not endereco_id:
        raise ValidationError("Delivery exige um endereço de entrega.")
    endereco = _buscar(Endereco, endereco_id, "O endereço não pertence a este cliente.", cliente=cliente, ativo=True)
    entregador = None
    entregador_id = _inteiro(bruto.get("entregador"), "Entregador")
    if entregador_id:
        entregador = _buscar(Entregador, entregador_id, "Entregador não encontrado.")
        validar_entregador(entregador)
    return endereco, entregador, decimal_ou_none(bruto.get("distancia_km")), _taxa_informada(bruto)


@transaction.atomic
def criar_pedido(dados, usuario=None) -> Pedido:
    tipo, modalidade, cliente, mesa, atendente = _validar_cabecalho(dados)
    entrega_dados = _validar_entrega(dados, cliente) if modalidade == Modalidade.DELIVERY else None
    resumo = calcular_resumo(dados, bloquear_cupom=True)
    pagamentos = normalizar_pagamentos(dados.get("pagamentos") or [])

    linhas = [
        LinhaConsumo(
            i.produto.pk if i.produto else None, i.combo.pk if i.combo else None, i.quantidade,
            [(a.pk, q) for a, q in i.adicionais],
        )
        for i in resumo.itens
    ]
    faltas = faltas_de_estoque(calcular_necessidades(linhas))
    if faltas:
        raise ValidationError(faltas)

    pedido = Pedido.objects.create(
        tipo_atendimento=tipo, modalidade=modalidade, cliente=cliente, mesa=mesa, atendente=atendente,
        observacoes=str(dados.get("observacoes") or "").strip()[:255], valor_total=resumo.total,
    )
    for calculado in resumo.itens:
        item = ItemPedido.objects.create(
            pedido=pedido, produto=calculado.produto, combo=calculado.combo, quantidade=calculado.quantidade,
            preco_base=calculado.preco_base, promocao=calculado.promocao, observacao=calculado.observacao,
        )
        ItemPedidoVariacao.objects.bulk_create(
            ItemPedidoVariacao(item=item, variacao=v, ajuste_preco=v.ajuste_preco) for v in calculado.variacoes
        )
        ItemPedidoAdicional.objects.bulk_create(
            ItemPedidoAdicional(item=item, adicional=a, quantidade=q, preco_unitario=a.preco)
            for a, q in calculado.adicionais
        )
    if entrega_dados:
        endereco, entregador, distancia, taxa = entrega_dados
        Entrega.objects.create(
            pedido=pedido, endereco=endereco, entregador=entregador, distancia_km=distancia, taxa=taxa,
            status=StatusEntrega.ATRIBUIDA if entregador else StatusEntrega.AGUARDANDO,
        )
    if resumo.cupom:
        try:
            with transaction.atomic():
                UtilizacaoCupom.objects.create(
                    pedido=pedido, cupom=resumo.cupom, cliente=cliente, valor_desconto=resumo.desconto
                )
        except IntegrityError:
            raise ValidationError(f"Este cliente já utilizou o cupom {resumo.cupom.codigo}.")
    HistoricoStatus.objects.create(pedido=pedido, status_novo=S.RECEBIDO, usuario=usuario, observacao="Pedido registrado")
    if pagamentos:
        registrar_pagamentos(pedido, [{"forma": f, "valor": str(v)} for f, v in pagamentos], usuario)
    return pedido


def status_permitidos(pedido, usuario) -> list[str]:
    """Próximos status válidos para o pedido e para o perfil do usuário."""
    meus_perfis = perfis_do_usuario(usuario)
    resultado = []
    for status in S.values:
        if status not in TRANSICOES[S(pedido.status)]:
            continue
        if status == S.SAIU_ENTREGA and not pedido.eh_delivery:
            continue
        if status == S.CONCLUIDO and pedido.eh_delivery and pedido.status != S.SAIU_ENTREGA:
            continue
        if meus_perfis & PERFIS_POR_STATUS[S(status)]:
            resultado.append(status)
    return resultado


def _exigir_autorizacao(pedido, novo, usuario):
    if usuario is None:
        return
    meus_perfis = perfis_do_usuario(usuario)
    if not meus_perfis & PERFIS_POR_STATUS[S(novo)]:
        raise PermissionDenied("Seu perfil não pode aplicar este status.")
    somente_entregador = meus_perfis == {perfis.ENTREGADOR}
    if somente_entregador:
        entrega = getattr(pedido, "entrega", None)
        funcionario = getattr(usuario, "funcionario", None)
        if not entrega or not entrega.entregador or entrega.entregador.funcionario_id != getattr(funcionario, "pk", None):
            raise PermissionDenied("Este pedido não está sob sua responsabilidade.")


@transaction.atomic
def alterar_status(pedido, novo, usuario=None, observacao="") -> Pedido:
    pedido = Pedido.objects.select_for_update().get(pk=pedido.pk)
    if novo not in S.values:
        raise ValidationError("Status inválido.")
    atual = S(pedido.status)
    novo = S(novo)
    if novo not in TRANSICOES[atual]:
        raise ValidationError(f"Não é possível passar de {atual.label} para {novo.label}.")
    _exigir_autorizacao(pedido, novo, usuario)

    if novo == S.SAIU_ENTREGA:
        if not pedido.eh_delivery:
            raise ValidationError("Somente pedidos de delivery saem para entrega.")
        if not pedido.entrega.entregador_id:
            raise ValidationError("Defina o entregador responsável antes da saída para entrega.")
    if novo == S.CONCLUIDO:
        if pedido.eh_delivery and atual != S.SAIU_ENTREGA:
            raise ValidationError("O delivery precisa sair para entrega antes de ser concluído.")
        pago = total_pago(pedido)
        if pago != pedido.valor_total:
            raise ValidationError(
                f"Os pagamentos ({formatar_brl(pago)}) precisam corresponder ao total "
                f"do pedido ({formatar_brl(pedido.valor_total)})."
            )
    if novo == S.EM_PREPARO:
        baixar_estoque_do_pedido(pedido, usuario)
    if novo == S.CANCELADO:
        agora = timezone.now()
        Pagamento.objects.filter(pedido=pedido, estornado_em__isnull=True).update(estornado_em=agora)
        UtilizacaoCupom.objects.filter(pedido=pedido, estornado_em__isnull=True).update(estornado_em=agora)

    pedido.status = novo
    pedido.save(update_fields=["status"])
    sincronizar_com_pedido(pedido)
    HistoricoStatus.objects.create(
        pedido=pedido, status_anterior=atual, status_novo=novo, usuario=usuario, observacao=observacao.strip()[:255]
    )
    return pedido


@transaction.atomic
def avaliar_pedido(pedido, nota, comentario="") -> Avaliacao:
    pedido = Pedido.objects.select_for_update().get(pk=pedido.pk)
    if pedido.status != S.CONCLUIDO:
        raise ValidationError("Somente pedidos concluídos podem ser avaliados.")
    if Avaliacao.objects.filter(pedido=pedido).exists():
        raise ValidationError("Este pedido já foi avaliado.")
    nota = _inteiro(nota, "Nota")
    if nota is None or not 1 <= nota <= 5:
        raise ValidationError("A nota deve estar entre 1 e 5.")
    return Avaliacao.objects.create(pedido=pedido, nota=nota, comentario=(comentario or "").strip())


def pedidos_visiveis(usuario):
    consulta = Pedido.objects.select_related("cliente", "mesa", "atendente", "entrega__entregador__funcionario")
    if perfis_do_usuario(usuario) == {perfis.ENTREGADOR}:
        funcionario = getattr(usuario, "funcionario", None)
        return consulta.filter(entrega__entregador__funcionario=funcionario)
    return consulta
