from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q


class FormaPagamento(models.TextChoices):
    DINHEIRO = "dinheiro", "Dinheiro"
    CREDITO = "credito", "Crédito"
    DEBITO = "debito", "Débito"
    PIX = "pix", "Pix"


class Pagamento(models.Model):
    pedido = models.ForeignKey(
        "pedidos.Pedido", on_delete=models.PROTECT, related_name="pagamentos", verbose_name="pedido"
    )
    forma = models.CharField("forma de pagamento", max_length=10, choices=FormaPagamento.choices)
    valor = models.DecimalField(
        "valor", max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    registrado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name="pagamentos_registrados", verbose_name="registrado por",
    )
    criado_em = models.DateTimeField("registrado em", auto_now_add=True, db_index=True)
    estornado_em = models.DateTimeField("estornado em", null=True, blank=True)

    class Meta:
        db_table = "pagamento"
        ordering = ["criado_em", "id"]
        verbose_name = "pagamento"
        verbose_name_plural = "pagamentos"
        constraints = [
            models.CheckConstraint(condition=Q(valor__gt=0), name="pagamento_valor_positivo"),
            models.CheckConstraint(condition=Q(forma__in=FormaPagamento.values), name="pagamento_forma_valida"),
        ]

    def __str__(self):
        return f"{self.get_forma_display()} · {self.valor}"
