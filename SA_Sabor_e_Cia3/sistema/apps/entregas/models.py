from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q


class TipoVeiculo(models.TextChoices):
    MOTO = "moto", "Moto"
    BICICLETA = "bicicleta", "Bicicleta"
    CARRO = "carro", "Carro"


class Entregador(models.Model):
    """Especialização 1:1 de Funcionário com os dados exclusivos da entrega."""

    funcionario = models.OneToOneField(
        "funcionarios.Funcionario", on_delete=models.PROTECT, related_name="entregador", verbose_name="funcionário"
    )
    veiculo = models.CharField("veículo", max_length=10, choices=TipoVeiculo.choices)
    placa = models.CharField("placa", max_length=8, null=True, blank=True, unique=True)
    ativo = models.BooleanField("ativo", default=True)

    class Meta:
        db_table = "entregador"
        ordering = ["funcionario__nome"]
        verbose_name = "entregador"
        verbose_name_plural = "entregadores"
        constraints = [
            models.CheckConstraint(condition=Q(veiculo__in=TipoVeiculo.values), name="entregador_veiculo_valido"),
        ]

    def __str__(self):
        return self.funcionario.nome

    def save(self, *args, **kwargs):
        self.placa = (self.placa or "").strip().upper() or None
        super().save(*args, **kwargs)


class FaixaTaxaEntrega(models.Model):
    distancia_maxima_km = models.DecimalField(
        "distância máxima (km)", max_digits=5, decimal_places=2, unique=True,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    valor = models.DecimalField("taxa", max_digits=8, decimal_places=2, validators=[MinValueValidator(0)])

    class Meta:
        db_table = "faixa_taxa_entrega"
        ordering = ["distancia_maxima_km"]
        verbose_name = "faixa de taxa de entrega"
        verbose_name_plural = "faixas de taxa de entrega"
        constraints = [
            models.CheckConstraint(condition=Q(distancia_maxima_km__gt=0), name="faixa_distancia_positiva"),
            models.CheckConstraint(condition=Q(valor__gte=0), name="faixa_valor_nao_negativo"),
        ]

    def __str__(self):
        return f"Até {self.distancia_maxima_km} km"


class StatusEntrega(models.TextChoices):
    AGUARDANDO = "aguardando", "Aguardando entregador"
    ATRIBUIDA = "atribuida", "Entregador definido"
    EM_ROTA = "em_rota", "Em rota"
    ENTREGUE = "entregue", "Entregue"
    CANCELADA = "cancelada", "Cancelada"


class Entrega(models.Model):
    pedido = models.OneToOneField(
        "pedidos.Pedido", on_delete=models.PROTECT, related_name="entrega", verbose_name="pedido"
    )
    endereco = models.ForeignKey(
        "clientes.Endereco", on_delete=models.PROTECT, related_name="entregas", verbose_name="endereço"
    )
    entregador = models.ForeignKey(
        Entregador, on_delete=models.PROTECT, null=True, blank=True,
        related_name="entregas", verbose_name="entregador responsável",
    )
    distancia_km = models.DecimalField(
        "distância (km)", max_digits=5, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(0)]
    )
    taxa = models.DecimalField("taxa de entrega", max_digits=8, decimal_places=2, validators=[MinValueValidator(0)])
    status = models.CharField(
        "status da entrega", max_length=10, choices=StatusEntrega.choices, default=StatusEntrega.AGUARDANDO,
        db_index=True,
    )

    class Meta:
        db_table = "entrega"
        ordering = ["-pedido__criado_em"]
        verbose_name = "entrega"
        verbose_name_plural = "entregas"
        constraints = [
            models.CheckConstraint(condition=Q(taxa__gte=0), name="entrega_taxa_nao_negativa"),
            models.CheckConstraint(condition=Q(status__in=StatusEntrega.values), name="entrega_status_valido"),
            models.CheckConstraint(
                condition=(
                    Q(entregador__isnull=False)
                    | Q(status__in=[StatusEntrega.AGUARDANDO, StatusEntrega.CANCELADA])
                ),
                name="entrega_em_andamento_exige_entregador",
            ),
        ]

    def __str__(self):
        return f"Entrega do pedido {self.pedido.codigo}"
