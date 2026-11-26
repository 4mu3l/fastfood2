from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q


class Categoria(models.Model):
    nome = models.CharField("nome", max_length=60, unique=True)
    descricao = models.CharField("descrição", max_length=200, blank=True)
    ordem = models.PositiveSmallIntegerField("ordem de exibição", default=0)

    class Meta:
        db_table = "categoria"
        ordering = ["ordem", "nome"]
        verbose_name = "categoria"
        verbose_name_plural = "categorias"

    def __str__(self):
        return self.nome


class Produto(models.Model):
    nome = models.CharField("nome", max_length=120, unique=True)
    descricao = models.TextField("descrição", blank=True)
    preco_base = models.DecimalField(
        "preço-base", max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    categoria = models.ForeignKey(
        Categoria, on_delete=models.PROTECT, related_name="produtos", verbose_name="categoria"
    )
    imagem = models.ImageField("imagem", upload_to="produtos/", null=True, blank=True)
    disponivel = models.BooleanField("disponível", default=True)
    criado_em = models.DateTimeField("cadastrado em", auto_now_add=True)
    ingredientes = models.ManyToManyField(
        "estoque.Ingrediente", through="ComposicaoProduto", related_name="produtos", verbose_name="ingredientes"
    )
    adicionais = models.ManyToManyField(
        "Adicional", through="ProdutoAdicional", related_name="produtos", blank=True, verbose_name="adicionais aceitos"
    )

    class Meta:
        db_table = "produto"
        ordering = ["categoria__ordem", "nome"]
        verbose_name = "produto"
        verbose_name_plural = "produtos"
        constraints = [
            models.CheckConstraint(condition=Q(preco_base__gt=0), name="produto_preco_positivo"),
        ]

    def __str__(self):
        return self.nome


class ComposicaoProduto(models.Model):
    """Ingredientes de um produto, na unidade de medida do próprio ingrediente."""

    produto = models.ForeignKey(Produto, on_delete=models.CASCADE, related_name="composicao", verbose_name="produto")
    ingrediente = models.ForeignKey(
        "estoque.Ingrediente", on_delete=models.PROTECT, related_name="composicoes", verbose_name="ingrediente"
    )
    quantidade = models.DecimalField(
        "quantidade", max_digits=10, decimal_places=3, validators=[MinValueValidator(Decimal("0.001"))]
    )

    class Meta:
        db_table = "composicao_produto"
        ordering = ["ingrediente__nome"]
        verbose_name = "ingrediente do produto"
        verbose_name_plural = "composição do produto"
        constraints = [
            models.UniqueConstraint(fields=["produto", "ingrediente"], name="composicao_ingrediente_unico"),
            models.CheckConstraint(condition=Q(quantidade__gt=0), name="composicao_quantidade_positiva"),
        ]

    def __str__(self):
        return f"{self.produto.nome}: {self.quantidade} {self.ingrediente.unidade} de {self.ingrediente.nome}"


class TipoVariacao(models.Model):
    nome = models.CharField("nome", max_length=60, unique=True, help_text="Ex.: Tamanho, Ponto da carne")
    obrigatorio = models.BooleanField(
        "escolha obrigatória", default=True, help_text="Exige uma opção quando o produto tiver variações deste tipo."
    )

    class Meta:
        db_table = "tipo_variacao"
        ordering = ["nome"]
        verbose_name = "tipo de variação"
        verbose_name_plural = "tipos de variação"

    def __str__(self):
        return self.nome


class Variacao(models.Model):
    produto = models.ForeignKey(Produto, on_delete=models.CASCADE, related_name="variacoes", verbose_name="produto")
    tipo = models.ForeignKey(TipoVariacao, on_delete=models.PROTECT, related_name="variacoes", verbose_name="tipo")
    nome = models.CharField("opção", max_length=60)
    ajuste_preco = models.DecimalField(
        "alteração de preço", max_digits=8, decimal_places=2, default=0,
        help_text="Valor somado ao preço-base. Pode ser negativo.",
    )
    ativa = models.BooleanField("ativa", default=True)

    class Meta:
        db_table = "variacao"
        ordering = ["produto__nome", "tipo__nome", "ajuste_preco", "nome"]
        verbose_name = "variação"
        verbose_name_plural = "variações"
        constraints = [
            models.UniqueConstraint(fields=["produto", "tipo", "nome"], name="variacao_unica_por_produto"),
        ]

    def __str__(self):
        return f"{self.produto.nome} · {self.tipo.nome}: {self.nome}"


class Adicional(models.Model):
    nome = models.CharField("nome", max_length=80, unique=True)
    preco = models.DecimalField("preço", max_digits=8, decimal_places=2, validators=[MinValueValidator(0)])
    ativo = models.BooleanField("ativo", default=True)
    ingrediente = models.ForeignKey(
        "estoque.Ingrediente", on_delete=models.PROTECT, null=True, blank=True,
        related_name="adicionais", verbose_name="ingrediente consumido",
    )
    quantidade_ingrediente = models.DecimalField(
        "quantidade consumida", max_digits=10, decimal_places=3, null=True, blank=True,
        validators=[MinValueValidator(Decimal("0.001"))],
    )

    class Meta:
        db_table = "adicional"
        ordering = ["nome"]
        verbose_name = "adicional"
        verbose_name_plural = "adicionais"
        constraints = [
            models.CheckConstraint(condition=Q(preco__gte=0), name="adicional_preco_nao_negativo"),
            models.CheckConstraint(
                condition=(
                    Q(ingrediente__isnull=True, quantidade_ingrediente__isnull=True)
                    | Q(ingrediente__isnull=False, quantidade_ingrediente__gt=0)
                ),
                name="adicional_ingrediente_com_quantidade",
            ),
        ]

    def __str__(self):
        return self.nome


class ProdutoAdicional(models.Model):
    produto = models.ForeignKey(Produto, on_delete=models.CASCADE, verbose_name="produto")
    adicional = models.ForeignKey(Adicional, on_delete=models.CASCADE, verbose_name="adicional")

    class Meta:
        db_table = "produto_adicional"
        verbose_name = "adicional do produto"
        verbose_name_plural = "adicionais do produto"
        constraints = [
            models.UniqueConstraint(fields=["produto", "adicional"], name="produto_adicional_unico"),
        ]


class Combo(models.Model):
    nome = models.CharField("nome", max_length=120, unique=True)
    descricao = models.TextField("descrição", blank=True)
    preco_promocional = models.DecimalField(
        "preço promocional", max_digits=10, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))]
    )
    imagem = models.ImageField("imagem", upload_to="combos/", null=True, blank=True)
    disponivel = models.BooleanField("disponível", default=True)
    produtos = models.ManyToManyField(Produto, through="ItemCombo", related_name="combos", verbose_name="produtos")

    class Meta:
        db_table = "combo"
        ordering = ["nome"]
        verbose_name = "combo"
        verbose_name_plural = "combos"
        constraints = [
            models.CheckConstraint(condition=Q(preco_promocional__gt=0), name="combo_preco_positivo"),
        ]

    def __str__(self):
        return self.nome

    @property
    def soma_individual(self):
        return sum((i.produto.preco_base * i.quantidade for i in self.itens.select_related("produto")), Decimal("0"))

    @property
    def economia(self):
        return self.soma_individual - self.preco_promocional

    @property
    def pode_ser_vendido(self):
        return self.disponivel and not self.itens.filter(produto__disponivel=False).exists()


class ItemCombo(models.Model):
    combo = models.ForeignKey(Combo, on_delete=models.CASCADE, related_name="itens", verbose_name="combo")
    produto = models.ForeignKey(Produto, on_delete=models.PROTECT, related_name="itens_combo", verbose_name="produto")
    quantidade = models.PositiveSmallIntegerField("quantidade", default=1, validators=[MinValueValidator(1)])

    class Meta:
        db_table = "item_combo"
        ordering = ["produto__nome"]
        verbose_name = "item do combo"
        verbose_name_plural = "itens do combo"
        constraints = [
            models.UniqueConstraint(fields=["combo", "produto"], name="item_combo_produto_unico"),
            models.CheckConstraint(condition=Q(quantidade__gt=0), name="item_combo_quantidade_positiva"),
        ]

    def __str__(self):
        return f"{self.quantidade}× {self.produto.nome}"
