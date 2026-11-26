from decimal import Decimal

from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from apps.core.utils import dinheiro


class TipoDesconto(models.TextChoices):
    VALOR = "valor", "Valor fixo (R$)"
    PERCENTUAL = "percentual", "Percentual (%)"


class Cupom(models.Model):
    codigo = models.CharField("código", max_length=30, unique=True)
    tipo_desconto = models.CharField("tipo de desconto", max_length=10, choices=TipoDesconto.choices)
    valor = models.DecimalField(
        "valor ou percentual", max_digits=8, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    data_inicio = models.DateTimeField("início da validade")
    data_fim = models.DateTimeField("término da validade")
    ativo = models.BooleanField("ativo", default=True)

    class Meta:
        db_table = "cupom"
        ordering = ["-data_inicio"]
        verbose_name = "cupom"
        verbose_name_plural = "cupons"
        constraints = [
            models.CheckConstraint(condition=Q(valor__gt=0), name="cupom_valor_positivo"),
            models.CheckConstraint(condition=Q(data_fim__gt=F("data_inicio")), name="cupom_periodo_valido"),
            models.CheckConstraint(
                condition=Q(tipo_desconto__in=TipoDesconto.values), name="cupom_tipo_valido"
            ),
            models.CheckConstraint(
                condition=~Q(tipo_desconto=TipoDesconto.PERCENTUAL) | Q(valor__lte=100),
                name="cupom_percentual_ate_100",
            ),
        ]

    def __str__(self):
        return self.codigo

    def save(self, *args, **kwargs):
        self.codigo = self.codigo.strip().upper()
        super().save(*args, **kwargs)

    def vigente(self, momento=None):
        momento = momento or timezone.now()
        return self.ativo and self.data_inicio <= momento <= self.data_fim

    def calcular_desconto(self, subtotal: Decimal) -> Decimal:
        if self.tipo_desconto == TipoDesconto.PERCENTUAL:
            desconto = subtotal * self.valor / 100
        else:
            desconto = self.valor
        return dinheiro(min(desconto, subtotal))

    @property
    def situacao(self):
        agora = timezone.now()
        if not self.ativo:
            return "Inativo"
        if agora < self.data_inicio:
            return "Agendado"
        return "Vigente" if agora <= self.data_fim else "Expirado"


class UtilizacaoCupom(models.Model):
    """Registra o uso. O cliente é repetido aqui para que o PostgreSQL garanta,
    com restrição UNIQUE, o limite de um uso por cliente."""

    pedido = models.OneToOneField(
        "pedidos.Pedido", on_delete=models.PROTECT, related_name="utilizacao_cupom", verbose_name="pedido"
    )
    cupom = models.ForeignKey(Cupom, on_delete=models.PROTECT, related_name="utilizacoes", verbose_name="cupom")
    cliente = models.ForeignKey(
        "clientes.Cliente", on_delete=models.PROTECT, related_name="cupons_utilizados", verbose_name="cliente"
    )
    valor_desconto = models.DecimalField("desconto aplicado", max_digits=10, decimal_places=2)
    utilizado_em = models.DateTimeField("utilizado em", auto_now_add=True)
    estornado_em = models.DateTimeField("estornado em", null=True, blank=True)

    class Meta:
        db_table = "utilizacao_cupom"
        ordering = ["-utilizado_em"]
        verbose_name = "utilização de cupom"
        verbose_name_plural = "utilizações de cupom"
        constraints = [
            models.UniqueConstraint(
                fields=["cupom", "cliente"], condition=Q(estornado_em__isnull=True),
                name="cupom_uso_unico_por_cliente",
            ),
            models.CheckConstraint(condition=Q(valor_desconto__gte=0), name="utilizacao_desconto_nao_negativo"),
        ]

    def __str__(self):
        return f"{self.cupom.codigo} · pedido {self.pedido_id}"


class Promocao(models.Model):
    nome = models.CharField("nome", max_length=120)
    descricao = models.TextField("descrição", blank=True)
    data_inicio = models.DateTimeField("início")
    data_fim = models.DateTimeField("término")
    produtos = models.ManyToManyField(
        "cardapio.Produto", through="PromocaoProduto", related_name="promocoes", verbose_name="produtos participantes"
    )

    class Meta:
        db_table = "promocao"
        ordering = ["-data_inicio"]
        verbose_name = "promoção"
        verbose_name_plural = "promoções"
        constraints = [
            models.UniqueConstraint(fields=["nome", "data_inicio"], name="promocao_nome_periodo_unico"),
            models.CheckConstraint(condition=Q(data_fim__gt=F("data_inicio")), name="promocao_periodo_valido"),
        ]

    def __str__(self):
        return self.nome

    @property
    def situacao(self):
        agora = timezone.now()
        if agora < self.data_inicio:
            return "Agendada"
        return "Vigente" if agora <= self.data_fim else "Encerrada"


class PromocaoProduto(models.Model):
    promocao = models.ForeignKey(Promocao, on_delete=models.CASCADE, related_name="itens", verbose_name="promoção")
    produto = models.ForeignKey(
        "cardapio.Produto", on_delete=models.PROTECT, related_name="itens_promocao", verbose_name="produto"
    )
    preco_promocional = models.DecimalField(
        "preço promocional", max_digits=10, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    percentual_desconto = models.DecimalField(
        "desconto (%)", max_digits=5, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(Decimal("0.01")), MaxValueValidator(100)],
    )

    class Meta:
        db_table = "promocao_produto"
        ordering = ["produto__nome"]
        verbose_name = "produto em promoção"
        verbose_name_plural = "produtos em promoção"
        constraints = [
            models.UniqueConstraint(fields=["promocao", "produto"], name="promocao_produto_unico"),
            models.CheckConstraint(
                condition=(
                    Q(preco_promocional__gt=0, percentual_desconto__isnull=True)
                    | Q(preco_promocional__isnull=True, percentual_desconto__gt=0, percentual_desconto__lte=100)
                ),
                name="promocao_preco_ou_percentual",
            ),
        ]

    def __str__(self):
        return f"{self.promocao.nome} · {self.produto.nome}"

    def preco_aplicado(self) -> Decimal:
        if self.preco_promocional is not None:
            return self.preco_promocional
        return dinheiro(self.produto.preco_base * (100 - self.percentual_desconto) / 100)
