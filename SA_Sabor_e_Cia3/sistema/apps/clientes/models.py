from django.db import models
from django.db.models import Q

from apps.core.utils import validar_cep, validar_telefone


class Cliente(models.Model):
    nome = models.CharField("nome", max_length=120)
    telefone = models.CharField("telefone", max_length=20, unique=True, validators=[validar_telefone])
    email = models.EmailField("e-mail", max_length=254, null=True, blank=True, unique=True)
    criado_em = models.DateTimeField("cadastrado em", auto_now_add=True)

    class Meta:
        db_table = "cliente"
        ordering = ["nome"]
        verbose_name = "cliente"
        verbose_name_plural = "clientes"

    def __str__(self):
        return f"{self.nome} · {self.telefone}"

    def save(self, *args, **kwargs):
        self.email = (self.email or "").strip().lower() or None
        super().save(*args, **kwargs)

    @property
    def enderecos_ativos(self):
        return self.enderecos.filter(ativo=True)


class Endereco(models.Model):
    """Entidade fraca de Cliente. Endereços já usados em entregas são imutáveis:
    uma edição cria nova versão e desativa a anterior, preservando o histórico."""

    cliente = models.ForeignKey(Cliente, on_delete=models.CASCADE, related_name="enderecos", verbose_name="cliente")
    apelido = models.CharField("identificação", max_length=40, blank=True, help_text="Ex.: Casa, Trabalho")
    logradouro = models.CharField("logradouro", max_length=150)
    numero = models.CharField("número", max_length=10)
    complemento = models.CharField("complemento", max_length=80, blank=True)
    bairro = models.CharField("bairro", max_length=80)
    cidade = models.CharField("cidade", max_length=80)
    uf = models.CharField("UF", max_length=2)
    cep = models.CharField("CEP", max_length=9, validators=[validar_cep])
    principal = models.BooleanField("principal", default=False)
    ativo = models.BooleanField("ativo", default=True)

    class Meta:
        db_table = "endereco"
        ordering = ["-principal", "id"]
        verbose_name = "endereço"
        verbose_name_plural = "endereços"
        constraints = [
            models.UniqueConstraint(
                fields=["cliente"],
                condition=Q(principal=True, ativo=True),
                name="endereco_um_principal_por_cliente",
            ),
            models.CheckConstraint(condition=Q(uf__regex=r"^[A-Z]{2}$"), name="endereco_uf_valida"),
        ]

    def __str__(self):
        complemento = f" ({self.complemento})" if self.complemento else ""
        return f"{self.logradouro}, {self.numero}{complemento} · {self.bairro}, {self.cidade}/{self.uf}"

    def save(self, *args, **kwargs):
        self.uf = (self.uf or "").upper()
        super().save(*args, **kwargs)
