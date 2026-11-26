from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from apps.core import perfis
from apps.core.utils import validar_cpf, validar_telefone


class PerfilAcesso(models.TextChoices):
    GERENTE = perfis.GERENTE, "Administrador/Gerente"
    ATENDENTE = perfis.ATENDENTE, "Atendente"
    COZINHEIRO = perfis.COZINHEIRO, "Cozinheiro"
    ENTREGADOR = perfis.ENTREGADOR, "Entregador"


class Cargo(models.Model):
    nome = models.CharField("nome", max_length=60, unique=True)
    descricao = models.CharField("descrição", max_length=200, blank=True)
    perfil = models.CharField("perfil de acesso", max_length=15, choices=PerfilAcesso.choices)
    percentual_comissao = models.DecimalField(
        "comissão sobre vendas (%)", max_digits=5, decimal_places=2, default=0,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )

    class Meta:
        db_table = "cargo"
        ordering = ["nome"]
        verbose_name = "cargo"
        verbose_name_plural = "cargos"
        constraints = [
            models.CheckConstraint(
                condition=Q(percentual_comissao__gte=0, percentual_comissao__lte=100),
                name="cargo_comissao_valida",
            ),
            models.CheckConstraint(condition=Q(perfil__in=PerfilAcesso.values), name="cargo_perfil_valido"),
        ]

    def __str__(self):
        return self.nome


class FuncionarioQuerySet(models.QuerySet):
    def com_perfil_ativo(self, perfil, data=None):
        data = data or timezone.localdate()
        return (
            self.filter(ativo=True, historico_cargos__cargo__perfil=perfil, historico_cargos__data_inicio__lte=data)
            .filter(Q(historico_cargos__data_fim__isnull=True) | Q(historico_cargos__data_fim__gte=data))
            .distinct()
        )


class Funcionario(models.Model):
    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="funcionario", verbose_name="usuário de acesso",
    )
    nome = models.CharField("nome", max_length=120)
    cpf = models.CharField("CPF", max_length=14, unique=True, validators=[validar_cpf])
    telefone = models.CharField("telefone", max_length=20, validators=[validar_telefone])
    email = models.EmailField("e-mail", blank=True)
    data_admissao = models.DateField("data de admissão", default=timezone.localdate)
    ativo = models.BooleanField("ativo", default=True)
    cargos = models.ManyToManyField(Cargo, through="HistoricoCargo", related_name="funcionarios", verbose_name="cargos")

    objects = FuncionarioQuerySet.as_manager()

    class Meta:
        db_table = "funcionario"
        ordering = ["nome"]
        verbose_name = "funcionário"
        verbose_name_plural = "funcionários"

    def __str__(self):
        return self.nome

    def cargos_vigentes(self, data=None):
        data = data or timezone.localdate()
        return Cargo.objects.filter(
            Q(historicocargo__data_fim__isnull=True) | Q(historicocargo__data_fim__gte=data),
            historicocargo__funcionario=self,
            historicocargo__data_inicio__lte=data,
        ).distinct()

    def tem_perfil(self, perfil, data=None):
        return self.ativo and self.cargos_vigentes(data).filter(perfil=perfil).exists()

    def percentual_comissao(self, data=None) -> Decimal:
        """Maior percentual entre os cargos de atendimento exercidos na data."""
        valores = self.cargos_vigentes(data).filter(perfil=perfis.ATENDENTE).values_list(
            "percentual_comissao", flat=True
        )
        return max(valores, default=Decimal("0"))

    @property
    def cargos_texto(self):
        return ", ".join(self.cargos_vigentes().values_list("nome", flat=True)) or "Sem cargo vigente"


class HistoricoCargo(models.Model):
    funcionario = models.ForeignKey(
        Funcionario, on_delete=models.CASCADE, related_name="historico_cargos", verbose_name="funcionário"
    )
    cargo = models.ForeignKey(Cargo, on_delete=models.PROTECT, verbose_name="cargo")
    data_inicio = models.DateField("início", default=timezone.localdate)
    data_fim = models.DateField("término", null=True, blank=True)

    class Meta:
        db_table = "historico_cargo"
        ordering = ["-data_inicio", "cargo__nome"]
        verbose_name = "período em cargo"
        verbose_name_plural = "histórico de cargos"
        constraints = [
            models.UniqueConstraint(
                fields=["funcionario", "cargo", "data_inicio"], name="historico_cargo_periodo_unico"
            ),
            models.UniqueConstraint(
                fields=["funcionario", "cargo"], condition=Q(data_fim__isnull=True),
                name="historico_cargo_um_aberto",
            ),
            models.CheckConstraint(
                condition=Q(data_fim__isnull=True) | Q(data_fim__gte=F("data_inicio")),
                name="historico_cargo_periodo_valido",
            ),
        ]

    def __str__(self):
        return f"{self.funcionario.nome} · {self.cargo.nome}"
