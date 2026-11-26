from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import DecimalField, ExpressionWrapper, F, OuterRef, Q, Subquery, Sum, Value
from django.db.models.functions import Coalesce

MOEDA = DecimalField(max_digits=12, decimal_places=2)


class TipoAtendimento(models.TextChoices):
    BALCAO = "balcao", "Balcão"
    TELEFONE = "telefone", "Telefone"
    APLICATIVO = "aplicativo", "Aplicativo"


class Modalidade(models.TextChoices):
    LOCAL = "local", "Consumo no local"
    RETIRADA = "retirada", "Retirada"
    DELIVERY = "delivery", "Delivery"


class StatusPedido(models.TextChoices):
    RECEBIDO = "recebido", "Recebido"
    EM_PREPARO = "em_preparo", "Em preparo"
    PRONTO = "pronto", "Pronto"
    SAIU_ENTREGA = "saiu_entrega", "Saiu para entrega"
    CONCLUIDO = "concluido", "Entregue/retirado"
    CANCELADO = "cancelado", "Cancelado"


STATUS_EM_ANDAMENTO = (
    StatusPedido.RECEBIDO, StatusPedido.EM_PREPARO, StatusPedido.PRONTO, StatusPedido.SAIU_ENTREGA,
)


class Mesa(models.Model):
    numero = models.PositiveSmallIntegerField("número", unique=True, validators=[MinValueValidator(1)])
    capacidade = models.PositiveSmallIntegerField("lugares", default=4, validators=[MinValueValidator(1)])
    ativa = models.BooleanField("ativa", default=True)

    class Meta:
        db_table = "mesa"
        ordering = ["numero"]
        verbose_name = "mesa"
        verbose_name_plural = "mesas"
        constraints = [
            models.CheckConstraint(condition=Q(numero__gt=0), name="mesa_numero_positivo"),
            models.CheckConstraint(condition=Q(capacidade__gt=0), name="mesa_capacidade_positiva"),
        ]

    def __str__(self):
        return f"Mesa {self.numero}"


class PedidoQuerySet(models.QuerySet):
    def validos(self):
        return self.exclude(status=StatusPedido.CANCELADO)

    def em_andamento(self):
        return self.filter(status__in=STATUS_EM_ANDAMENTO)


class Pedido(models.Model):
    """O código identificador do pedido é a chave primária."""

    tipo_atendimento = models.CharField("tipo de atendimento", max_length=10, choices=TipoAtendimento.choices)
    modalidade = models.CharField("modalidade", max_length=10, choices=Modalidade.choices)
    cliente = models.ForeignKey(
        "clientes.Cliente", on_delete=models.PROTECT, null=True, blank=True,
        related_name="pedidos", verbose_name="cliente",
    )
    mesa = models.ForeignKey(
        Mesa, on_delete=models.PROTECT, null=True, blank=True, related_name="pedidos", verbose_name="mesa"
    )
    atendente = models.ForeignKey(
        "funcionarios.Funcionario", on_delete=models.PROTECT,
        related_name="pedidos_atendidos", verbose_name="atendente",
    )
    status = models.CharField(
        "status atual", max_length=12, choices=StatusPedido.choices, default=StatusPedido.RECEBIDO, db_index=True
    )
    observacoes = models.CharField("observações", max_length=255, blank=True)
    valor_total = models.DecimalField("valor total", max_digits=10, decimal_places=2, default=0)
    criado_em = models.DateTimeField("registrado em", auto_now_add=True, db_index=True)

    objects = PedidoQuerySet.as_manager()

    class Meta:
        db_table = "pedido"
        ordering = ["-criado_em", "-id"]
        verbose_name = "pedido"
        verbose_name_plural = "pedidos"
        permissions = [
            ("atualizar_status", "Pode atualizar o status de pedidos"),
            ("ver_relatorios", "Pode consultar relatórios gerenciais"),
        ]
        constraints = [
            models.CheckConstraint(condition=Q(valor_total__gte=0), name="pedido_total_nao_negativo"),
            models.CheckConstraint(
                condition=Q(tipo_atendimento__in=TipoAtendimento.values), name="pedido_tipo_valido"
            ),
            models.CheckConstraint(condition=Q(modalidade__in=Modalidade.values), name="pedido_modalidade_valida"),
            models.CheckConstraint(condition=Q(status__in=StatusPedido.values), name="pedido_status_valido"),
            models.CheckConstraint(
                condition=(
                    Q(modalidade=Modalidade.LOCAL, mesa__isnull=False)
                    | (~Q(modalidade=Modalidade.LOCAL) & Q(mesa__isnull=True))
                ),
                name="pedido_mesa_somente_consumo_local",
            ),
            models.CheckConstraint(
                condition=(
                    Q(cliente__isnull=False)
                    | (~Q(modalidade=Modalidade.DELIVERY) & ~Q(tipo_atendimento=TipoAtendimento.APLICATIVO))
                ),
                name="pedido_cliente_em_delivery_ou_app",
            ),
            models.CheckConstraint(
                condition=Q(tipo_atendimento=TipoAtendimento.BALCAO) | ~Q(modalidade=Modalidade.LOCAL),
                name="pedido_consumo_local_somente_balcao",
            ),
        ]

    def __str__(self):
        return self.codigo

    @property
    def codigo(self):
        return f"#{self.pk:05d}" if self.pk else "Novo"

    @property
    def subtotal(self) -> Decimal:
        return sum((item.subtotal for item in self.itens.all()), Decimal("0.00"))

    @property
    def desconto(self) -> Decimal:
        utilizacao = getattr(self, "utilizacao_cupom", None)
        return utilizacao.valor_desconto if utilizacao else Decimal("0.00")

    @property
    def taxa_entrega(self) -> Decimal:
        entrega = getattr(self, "entrega", None)
        return entrega.taxa if entrega else Decimal("0.00")

    @property
    def total_pago(self) -> Decimal:
        return sum((p.valor for p in self.pagamentos.all() if p.estornado_em is None), Decimal("0.00"))

    @property
    def saldo_a_pagar(self) -> Decimal:
        return max(self.valor_total - self.total_pago, Decimal("0.00"))

    @property
    def situacao_pagamento(self):
        pago = self.total_pago
        if self.status == StatusPedido.CANCELADO:
            return "Estornado" if self.pagamentos.exists() else "Cancelado"
        if pago >= self.valor_total:
            return "Pago"
        return "Parcial" if pago > 0 else "Pendente"

    @property
    def eh_delivery(self):
        return self.modalidade == Modalidade.DELIVERY

    @property
    def pode_ser_avaliado(self):
        return self.status == StatusPedido.CONCLUIDO and not hasattr(self, "avaliacao")


class ItemPedidoQuerySet(models.QuerySet):
    def com_subtotal(self):
        variacoes = (
            ItemPedidoVariacao.objects.filter(item=OuterRef("pk")).order_by().values("item")
            .annotate(soma=Sum("ajuste_preco")).values("soma")
        )
        adicionais = (
            ItemPedidoAdicional.objects.filter(item=OuterRef("pk")).order_by().values("item")
            .annotate(soma=Sum(F("preco_unitario") * F("quantidade"), output_field=MOEDA)).values("soma")
        )
        zero = Value(Decimal("0"), output_field=MOEDA)
        return self.annotate(
            valor_variacoes=Coalesce(Subquery(variacoes, output_field=MOEDA), zero),
            valor_adicionais=Coalesce(Subquery(adicionais, output_field=MOEDA), zero),
        ).annotate(
            valor_item=ExpressionWrapper(
                (F("preco_base") + F("valor_variacoes") + F("valor_adicionais")) * F("quantidade"),
                output_field=MOEDA,
            )
        )


class ItemPedido(models.Model):
    pedido = models.ForeignKey(Pedido, on_delete=models.CASCADE, related_name="itens", verbose_name="pedido")
    produto = models.ForeignKey(
        "cardapio.Produto", on_delete=models.PROTECT, null=True, blank=True,
        related_name="itens_pedido", verbose_name="produto",
    )
    combo = models.ForeignKey(
        "cardapio.Combo", on_delete=models.PROTECT, null=True, blank=True,
        related_name="itens_pedido", verbose_name="combo",
    )
    quantidade = models.PositiveSmallIntegerField("quantidade", validators=[MinValueValidator(1)])
    preco_base = models.DecimalField("preço unitário praticado", max_digits=10, decimal_places=2)
    promocao = models.ForeignKey(
        "promocoes.Promocao", on_delete=models.PROTECT, null=True, blank=True,
        related_name="itens_vendidos", verbose_name="promoção aplicada",
    )
    observacao = models.CharField("observação", max_length=255, blank=True)

    objects = ItemPedidoQuerySet.as_manager()

    class Meta:
        db_table = "item_pedido"
        ordering = ["id"]
        verbose_name = "item do pedido"
        verbose_name_plural = "itens do pedido"
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(produto__isnull=False, combo__isnull=True) | Q(produto__isnull=True, combo__isnull=False)
                ),
                name="item_produto_ou_combo",
            ),
            models.CheckConstraint(condition=Q(quantidade__gt=0), name="item_quantidade_positiva"),
            models.CheckConstraint(condition=Q(preco_base__gte=0), name="item_preco_nao_negativo"),
            models.CheckConstraint(
                condition=Q(promocao__isnull=True) | Q(produto__isnull=False), name="item_promocao_somente_produto"
            ),
        ]

    def __str__(self):
        return f"{self.quantidade}× {self.nome}"

    @property
    def nome(self):
        return self.produto.nome if self.produto_id else self.combo.nome

    @property
    def preco_unitario(self) -> Decimal:
        variacoes = sum((v.ajuste_preco for v in self.variacoes.all()), Decimal("0"))
        adicionais = sum((a.preco_unitario * a.quantidade for a in self.adicionais.all()), Decimal("0"))
        return self.preco_base + variacoes + adicionais

    @property
    def subtotal(self) -> Decimal:
        return self.preco_unitario * self.quantidade


class ItemPedidoVariacao(models.Model):
    item = models.ForeignKey(ItemPedido, on_delete=models.CASCADE, related_name="variacoes", verbose_name="item")
    variacao = models.ForeignKey(
        "cardapio.Variacao", on_delete=models.PROTECT, related_name="itens_pedido", verbose_name="variação"
    )
    ajuste_preco = models.DecimalField("alteração de preço praticada", max_digits=8, decimal_places=2)

    class Meta:
        db_table = "item_pedido_variacao"
        verbose_name = "variação do item"
        verbose_name_plural = "variações do item"
        constraints = [
            models.UniqueConstraint(fields=["item", "variacao"], name="item_variacao_unica"),
        ]


class ItemPedidoAdicional(models.Model):
    item = models.ForeignKey(ItemPedido, on_delete=models.CASCADE, related_name="adicionais", verbose_name="item")
    adicional = models.ForeignKey(
        "cardapio.Adicional", on_delete=models.PROTECT, related_name="itens_pedido", verbose_name="adicional"
    )
    quantidade = models.PositiveSmallIntegerField("quantidade", default=1, validators=[MinValueValidator(1)])
    preco_unitario = models.DecimalField("preço praticado", max_digits=8, decimal_places=2)

    class Meta:
        db_table = "item_pedido_adicional"
        verbose_name = "adicional do item"
        verbose_name_plural = "adicionais do item"
        constraints = [
            models.UniqueConstraint(fields=["item", "adicional"], name="item_adicional_unico"),
            models.CheckConstraint(condition=Q(quantidade__gt=0), name="item_adicional_quantidade_positiva"),
            models.CheckConstraint(condition=Q(preco_unitario__gte=0), name="item_adicional_preco_nao_negativo"),
        ]


class HistoricoStatus(models.Model):
    """Trilha imutável: um gatilho no PostgreSQL impede UPDATE e DELETE."""

    pedido = models.ForeignKey(Pedido, on_delete=models.PROTECT, related_name="historico", verbose_name="pedido")
    status_anterior = models.CharField(
        "status anterior", max_length=12, choices=StatusPedido.choices, null=True, blank=True
    )
    status_novo = models.CharField("novo status", max_length=12, choices=StatusPedido.choices)
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="alteracoes_status", verbose_name="alterado por",
    )
    observacao = models.CharField("observação", max_length=255, blank=True)
    data_hora = models.DateTimeField("data e hora", auto_now_add=True, db_index=True)

    class Meta:
        db_table = "historico_status"
        ordering = ["data_hora", "id"]
        verbose_name = "histórico de status"
        verbose_name_plural = "históricos de status"
        constraints = [
            models.CheckConstraint(condition=Q(status_novo__in=StatusPedido.values), name="historico_status_valido"),
            models.CheckConstraint(
                condition=Q(status_anterior__isnull=True) | ~Q(status_anterior=F("status_novo")),
                name="historico_status_muda_valor",
            ),
        ]

    def __str__(self):
        return f"{self.pedido.codigo}: {self.get_status_novo_display()}"

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("O histórico de status não pode ser alterado.")
        super().save(*args, **kwargs)


class Avaliacao(models.Model):
    pedido = models.OneToOneField(Pedido, on_delete=models.PROTECT, related_name="avaliacao", verbose_name="pedido")
    nota = models.PositiveSmallIntegerField("nota", validators=[MinValueValidator(1), MaxValueValidator(5)])
    comentario = models.TextField("comentário", blank=True)
    criado_em = models.DateTimeField("data", auto_now_add=True)

    class Meta:
        db_table = "avaliacao"
        ordering = ["-criado_em"]
        verbose_name = "avaliação"
        verbose_name_plural = "avaliações"
        constraints = [
            models.CheckConstraint(condition=Q(nota__gte=1, nota__lte=5), name="avaliacao_nota_valida"),
        ]

    def __str__(self):
        return f"{self.pedido.codigo}: {self.nota}/5"
