from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Q

from apps.core.utils import validar_telefone


class Fornecedor(models.Model):
    nome = models.CharField("nome", max_length=120, unique=True)
    cnpj = models.CharField("CNPJ", max_length=18, null=True, blank=True, unique=True)
    telefone = models.CharField("telefone", max_length=20, validators=[validar_telefone])
    email = models.EmailField("e-mail", blank=True)

    class Meta:
        db_table = "fornecedor"
        ordering = ["nome"]
        verbose_name = "fornecedor"
        verbose_name_plural = "fornecedores"

    def __str__(self):
        return self.nome

    def save(self, *args, **kwargs):
        self.cnpj = (self.cnpj or "").strip() or None
        super().save(*args, **kwargs)


class UnidadeMedida(models.TextChoices):
    QUILO = "kg", "Quilo (kg)"
    GRAMA = "g", "Grama (g)"
    LITRO = "L", "Litro (L)"
    MILILITRO = "mL", "Mililitro (mL)"
    UNIDADE = "un", "Unidade (un)"
    FATIA = "fatia", "Fatia"


class IngredienteQuerySet(models.QuerySet):
    def estoque_baixo(self):
        return self.filter(quantidade_estoque__lte=F("estoque_minimo"))


class Ingrediente(models.Model):
    nome = models.CharField("nome", max_length=100, unique=True)
    unidade = models.CharField("unidade de medida", max_length=5, choices=UnidadeMedida.choices)
    quantidade_estoque = models.DecimalField(
        "quantidade em estoque", max_digits=12, decimal_places=3, default=0, validators=[MinValueValidator(0)]
    )
    estoque_minimo = models.DecimalField(
        "estoque mínimo", max_digits=12, decimal_places=3, default=0, validators=[MinValueValidator(0)]
    )
    fornecedor = models.ForeignKey(
        Fornecedor, on_delete=models.PROTECT, related_name="ingredientes", verbose_name="fornecedor"
    )

    objects = IngredienteQuerySet.as_manager()

    class Meta:
        db_table = "ingrediente"
        ordering = ["nome"]
        verbose_name = "ingrediente"
        verbose_name_plural = "ingredientes"
        constraints = [
            models.CheckConstraint(condition=Q(quantidade_estoque__gte=0), name="ingrediente_estoque_nao_negativo"),
            models.CheckConstraint(condition=Q(estoque_minimo__gte=0), name="ingrediente_minimo_nao_negativo"),
            models.CheckConstraint(
                condition=Q(unidade__in=UnidadeMedida.values), name="ingrediente_unidade_valida"
            ),
        ]

    def __str__(self):
        return f"{self.nome} ({self.unidade})"

    @property
    def estoque_baixo(self):
        return self.quantidade_estoque <= self.estoque_minimo


class TipoMovimentacao(models.TextChoices):
    ENTRADA = "entrada", "Entrada de mercadoria"
    SAIDA_PEDIDO = "saida_pedido", "Saída por pedido"
    AJUSTE_ENTRADA = "ajuste_entrada", "Ajuste positivo"
    AJUSTE_SAIDA = "ajuste_saida", "Ajuste negativo"
    PERDA = "perda", "Perda ou descarte"


TIPOS_DE_SAIDA = {TipoMovimentacao.SAIDA_PEDIDO, TipoMovimentacao.AJUSTE_SAIDA, TipoMovimentacao.PERDA}


class MovimentacaoEstoque(models.Model):
    """Livro-razão do estoque. Um gatilho no PostgreSQL impede UPDATE e DELETE."""

    ingrediente = models.ForeignKey(
        Ingrediente, on_delete=models.PROTECT, related_name="movimentacoes", verbose_name="ingrediente"
    )
    tipo = models.CharField("tipo", max_length=15, choices=TipoMovimentacao.choices)
    quantidade = models.DecimalField(
        "quantidade", max_digits=12, decimal_places=3, validators=[MinValueValidator(Decimal("0.001"))]
    )
    saldo_apos = models.DecimalField("saldo após", max_digits=12, decimal_places=3)
    pedido = models.ForeignKey(
        "pedidos.Pedido", on_delete=models.PROTECT, null=True, blank=True,
        related_name="movimentacoes_estoque", verbose_name="pedido",
    )
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="movimentacoes_estoque", verbose_name="registrado por",
    )
    observacao = models.CharField("observação", max_length=255, blank=True)
    criado_em = models.DateTimeField("data e hora", auto_now_add=True, db_index=True)

    class Meta:
        db_table = "movimentacao_estoque"
        ordering = ["-criado_em", "-id"]
        verbose_name = "movimentação de estoque"
        verbose_name_plural = "movimentações de estoque"
        constraints = [
            models.CheckConstraint(condition=Q(quantidade__gt=0), name="movimentacao_quantidade_positiva"),
            models.CheckConstraint(condition=Q(saldo_apos__gte=0), name="movimentacao_saldo_nao_negativo"),
            models.CheckConstraint(
                condition=Q(tipo__in=TipoMovimentacao.values), name="movimentacao_tipo_valido"
            ),
            models.CheckConstraint(
                condition=(
                    Q(tipo=TipoMovimentacao.SAIDA_PEDIDO, pedido__isnull=False)
                    | (~Q(tipo=TipoMovimentacao.SAIDA_PEDIDO) & Q(pedido__isnull=True))
                ),
                name="movimentacao_pedido_somente_em_saida",
            ),
            # Impede, no próprio banco, a baixa duplicada de um pedido.
            models.UniqueConstraint(
                fields=["pedido", "ingrediente"],
                condition=Q(tipo=TipoMovimentacao.SAIDA_PEDIDO),
                name="movimentacao_baixa_unica_por_pedido",
            ),
        ]

    def __str__(self):
        return f"{self.get_tipo_display()} · {self.ingrediente.nome}"

    def save(self, *args, **kwargs):
        if self.pk:
            raise ValidationError("Movimentações de estoque não podem ser alteradas.")
        super().save(*args, **kwargs)

    @property
    def eh_saida(self):
        return self.tipo in TIPOS_DE_SAIDA
