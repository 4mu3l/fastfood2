"""Tabelas do banco de dados. Cada classe vira uma tabela no PostgreSQL."""
from decimal import Decimal

from django.contrib.auth.models import User
from django.db import models, transaction
from django.utils import timezone


# =====================================================================
# Clientes e salão
# =====================================================================

class Cliente(models.Model):
    nome = models.CharField(max_length=100)
    telefone = models.CharField(max_length=20, unique=True)
    email = models.EmailField(blank=True)

    class Meta:
        db_table = "cliente"
        ordering = ["nome"]

    def __str__(self):
        return self.nome


class Endereco(models.Model):
    """Entidade fraca: um cliente pode ter vários endereços."""

    cliente = models.ForeignKey(Cliente, on_delete=models.CASCADE)
    rua = models.CharField(max_length=100)
    numero = models.CharField("número", max_length=10)
    complemento = models.CharField(max_length=50, blank=True)
    bairro = models.CharField(max_length=60)
    cidade = models.CharField(max_length=60)
    principal = models.BooleanField(default=False)

    class Meta:
        db_table = "endereco"
        ordering = ["-principal", "id"]
        verbose_name = "endereço"

    def __str__(self):
        return f"{self.rua}, {self.numero} - {self.bairro}, {self.cidade}"


class Mesa(models.Model):
    numero = models.PositiveIntegerField("número", unique=True)
    lugares = models.PositiveIntegerField(default=4)

    class Meta:
        db_table = "mesa"
        ordering = ["numero"]

    def __str__(self):
        return f"Mesa {self.numero}"


# =====================================================================
# Estoque
# =====================================================================

class Fornecedor(models.Model):
    nome = models.CharField(max_length=100, unique=True)
    telefone = models.CharField(max_length=20)
    email = models.EmailField(blank=True)

    class Meta:
        db_table = "fornecedor"
        ordering = ["nome"]
        verbose_name_plural = "fornecedores"

    def __str__(self):
        return self.nome


class Ingrediente(models.Model):
    UNIDADES = [("kg", "Quilo"), ("g", "Grama"), ("L", "Litro"), ("mL", "Mililitro"), ("un", "Unidade")]

    nome = models.CharField(max_length=100, unique=True)
    unidade = models.CharField(max_length=2, choices=UNIDADES)
    quantidade_estoque = models.DecimalField("quantidade em estoque", max_digits=10, decimal_places=2, default=0)
    estoque_minimo = models.DecimalField("estoque mínimo", max_digits=10, decimal_places=2, default=0)
    fornecedor = models.ForeignKey(Fornecedor, on_delete=models.PROTECT)

    class Meta:
        db_table = "ingrediente"
        ordering = ["nome"]

    def __str__(self):
        return f"{self.nome} ({self.unidade})"

    def estoque_baixo(self):
        return self.quantidade_estoque <= self.estoque_minimo


class MovimentacaoEstoque(models.Model):
    """Histórico do estoque: cada entrada ou saída vira uma linha."""

    TIPOS = [("entrada", "Entrada"), ("saida", "Saída")]

    ingrediente = models.ForeignKey(Ingrediente, on_delete=models.PROTECT)
    tipo = models.CharField(max_length=7, choices=TIPOS)
    quantidade = models.DecimalField(max_digits=10, decimal_places=2)
    pedido = models.ForeignKey("Pedido", on_delete=models.PROTECT, null=True, blank=True)
    observacao = models.CharField("observação", max_length=100, blank=True)
    data = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "movimentacao_estoque"
        ordering = ["-data"]
        verbose_name = "movimentação de estoque"
        constraints = [
            models.CheckConstraint(condition=models.Q(quantidade__gt=0), name="movimentacao_quantidade_positiva"),
        ]

    def save(self, *args, **kwargs):
        """Ao registrar a movimentação, atualiza o estoque do ingrediente."""
        if self.pk is None:
            if self.tipo == "entrada":
                self.ingrediente.quantidade_estoque += self.quantidade
            else:
                self.ingrediente.quantidade_estoque -= self.quantidade
            self.ingrediente.save()
        super().save(*args, **kwargs)


# =====================================================================
# Cardápio
# =====================================================================

class Categoria(models.Model):
    nome = models.CharField(max_length=50, unique=True)

    class Meta:
        db_table = "categoria"
        ordering = ["nome"]

    def __str__(self):
        return self.nome


class Adicional(models.Model):
    """Extra opcional, como bacon extra. Pode gastar um ingrediente do estoque."""

    nome = models.CharField(max_length=60, unique=True)
    preco = models.DecimalField("preço", max_digits=6, decimal_places=2)
    ingrediente = models.ForeignKey(Ingrediente, on_delete=models.PROTECT, null=True, blank=True)
    quantidade_ingrediente = models.DecimalField(
        "quantidade do ingrediente", max_digits=8, decimal_places=2, null=True, blank=True
    )

    class Meta:
        db_table = "adicional"
        ordering = ["nome"]
        verbose_name_plural = "adicionais"

    def __str__(self):
        return f"{self.nome} (+R$ {self.preco})"


class Produto(models.Model):
    nome = models.CharField(max_length=100, unique=True)
    categoria = models.ForeignKey(Categoria, on_delete=models.PROTECT)
    descricao = models.TextField("descrição", blank=True)
    preco = models.DecimalField("preço", max_digits=8, decimal_places=2)
    imagem = models.ImageField(upload_to="produtos/", blank=True)
    disponivel = models.BooleanField("disponível", default=True)
    # N:N com Ingrediente, guardando a quantidade (tabela composicao_produto).
    ingredientes = models.ManyToManyField(Ingrediente, through="ComposicaoProduto")
    # N:N com Adicional: quais adicionais o produto aceita (tabela produto_adicional).
    adicionais = models.ManyToManyField(Adicional, blank=True, db_table="produto_adicional")

    class Meta:
        db_table = "produto"
        ordering = ["nome"]
        constraints = [
            models.CheckConstraint(condition=models.Q(preco__gt=0), name="produto_preco_positivo"),
        ]

    def __str__(self):
        return self.nome

    def preco_atual(self):
        """Preço de venda hoje: usa o preço promocional se houver promoção vigente."""
        hoje = timezone.localdate()
        promocao = self.promocaoproduto_set.filter(
            promocao__data_inicio__lte=hoje, promocao__data_fim__gte=hoje
        ).order_by("preco_promocional").first()
        if promocao and promocao.preco_promocional < self.preco:
            return promocao.preco_promocional
        return self.preco


class ComposicaoProduto(models.Model):
    """Receita: quanto de cada ingrediente vai em uma unidade do produto."""

    produto = models.ForeignKey(Produto, on_delete=models.CASCADE)
    ingrediente = models.ForeignKey(Ingrediente, on_delete=models.PROTECT)
    quantidade = models.DecimalField(max_digits=8, decimal_places=2)

    class Meta:
        db_table = "composicao_produto"
        constraints = [
            models.UniqueConstraint(fields=["produto", "ingrediente"], name="composicao_ingrediente_unico"),
        ]


class TipoVariacao(models.Model):
    """Grupo de opções, como Tamanho ou Ponto da carne."""

    nome = models.CharField(max_length=50, unique=True)

    class Meta:
        db_table = "tipo_variacao"
        ordering = ["nome"]
        verbose_name = "tipo de variação"
        verbose_name_plural = "tipos de variação"

    def __str__(self):
        return self.nome


class Variacao(models.Model):
    """Opção de um produto que muda o preço, como Tamanho: Duplo (+R$ 8,00)."""

    produto = models.ForeignKey(Produto, on_delete=models.CASCADE)
    tipo = models.ForeignKey(TipoVariacao, on_delete=models.PROTECT)
    nome = models.CharField(max_length=50)
    acrescimo = models.DecimalField("acréscimo no preço", max_digits=6, decimal_places=2, default=0)

    class Meta:
        db_table = "variacao"
        ordering = ["produto__nome", "tipo__nome", "nome"]
        verbose_name = "variação"
        verbose_name_plural = "variações"

    def __str__(self):
        return f"{self.produto} - {self.tipo}: {self.nome} (+R$ {self.acrescimo})"


class Combo(models.Model):
    """Dois ou mais produtos vendidos juntos por um preço promocional."""

    nome = models.CharField(max_length=100, unique=True)
    descricao = models.TextField("descrição", blank=True)
    preco = models.DecimalField("preço do combo", max_digits=8, decimal_places=2)
    disponivel = models.BooleanField("disponível", default=True)
    produtos = models.ManyToManyField(Produto, through="ItemCombo")

    class Meta:
        db_table = "combo"
        ordering = ["nome"]

    def __str__(self):
        return self.nome


class ItemCombo(models.Model):
    combo = models.ForeignKey(Combo, on_delete=models.CASCADE)
    produto = models.ForeignKey(Produto, on_delete=models.PROTECT)
    quantidade = models.PositiveIntegerField(default=1)

    class Meta:
        db_table = "item_combo"


# =====================================================================
# Equipe e entregas
# =====================================================================

class Cargo(models.Model):
    nome = models.CharField(max_length=50, unique=True)
    percentual_comissao = models.DecimalField("comissão (%)", max_digits=5, decimal_places=2, default=0)

    class Meta:
        db_table = "cargo"
        ordering = ["nome"]

    def __str__(self):
        return self.nome


class Funcionario(models.Model):
    nome = models.CharField(max_length=100)
    cpf = models.CharField("CPF", max_length=14, unique=True)
    telefone = models.CharField(max_length=20)
    ativo = models.BooleanField(default=True)
    usuario = models.OneToOneField(User, on_delete=models.SET_NULL, null=True, blank=True)
    # N:N com Cargo, guardando o período (tabela historico_cargo).
    cargos = models.ManyToManyField(Cargo, through="HistoricoCargo")

    class Meta:
        db_table = "funcionario"
        ordering = ["nome"]
        verbose_name = "funcionário"

    def __str__(self):
        return self.nome

    def cargos_atuais(self):
        """Cargos que o funcionário exerce hoje."""
        hoje = timezone.localdate()
        periodos = self.historicocargo_set.filter(data_inicio__lte=hoje)
        periodos = periodos.filter(models.Q(data_fim__isnull=True) | models.Q(data_fim__gte=hoje))
        return [periodo.cargo for periodo in periodos.select_related("cargo")]


class HistoricoCargo(models.Model):
    """Período em que um funcionário exerceu um cargo."""

    funcionario = models.ForeignKey(Funcionario, on_delete=models.CASCADE)
    cargo = models.ForeignKey(Cargo, on_delete=models.PROTECT)
    data_inicio = models.DateField("início", default=timezone.localdate)
    data_fim = models.DateField("término", null=True, blank=True)

    class Meta:
        db_table = "historico_cargo"
        ordering = ["-data_inicio"]


class Entregador(models.Model):
    """Especialização do funcionário que faz entregas (relacionamento 1:1)."""

    VEICULOS = [("moto", "Moto"), ("bicicleta", "Bicicleta"), ("carro", "Carro")]

    funcionario = models.OneToOneField(Funcionario, on_delete=models.PROTECT)
    veiculo = models.CharField("veículo", max_length=10, choices=VEICULOS)
    placa = models.CharField(max_length=8, blank=True)

    class Meta:
        db_table = "entregador"
        ordering = ["funcionario__nome"]
        verbose_name_plural = "entregadores"

    def __str__(self):
        return self.funcionario.nome


class FaixaTaxaEntrega(models.Model):
    """Taxa de entrega cobrada até certa distância."""

    distancia_maxima_km = models.DecimalField("distância máxima (km)", max_digits=5, decimal_places=1, unique=True)
    valor = models.DecimalField(max_digits=6, decimal_places=2)

    class Meta:
        db_table = "faixa_taxa_entrega"
        ordering = ["distancia_maxima_km"]
        verbose_name = "faixa de taxa de entrega"
        verbose_name_plural = "taxas de entrega"

    def __str__(self):
        return f"Até {self.distancia_maxima_km} km: R$ {self.valor}"


# =====================================================================
# Promoções e cupons
# =====================================================================

class Promocao(models.Model):
    nome = models.CharField(max_length=100)
    descricao = models.TextField("descrição", blank=True)
    data_inicio = models.DateField("início")
    data_fim = models.DateField("término")
    produtos = models.ManyToManyField(Produto, through="PromocaoProduto")

    class Meta:
        db_table = "promocao"
        ordering = ["-data_inicio"]
        verbose_name = "promoção"
        verbose_name_plural = "promoções"

    def __str__(self):
        return self.nome

    def situacao(self):
        hoje = timezone.localdate()
        if hoje < self.data_inicio:
            return "Agendada"
        if hoje > self.data_fim:
            return "Encerrada"
        return "Vigente"


class PromocaoProduto(models.Model):
    promocao = models.ForeignKey(Promocao, on_delete=models.CASCADE)
    produto = models.ForeignKey(Produto, on_delete=models.PROTECT)
    preco_promocional = models.DecimalField("preço promocional", max_digits=8, decimal_places=2)

    class Meta:
        db_table = "promocao_produto"


class Cupom(models.Model):
    TIPOS = [("valor", "Valor em reais"), ("percentual", "Percentual")]

    codigo = models.CharField("código", max_length=20, unique=True)
    tipo_desconto = models.CharField("tipo de desconto", max_length=10, choices=TIPOS)
    valor = models.DecimalField(max_digits=6, decimal_places=2)
    data_inicio = models.DateField("início")
    data_fim = models.DateField("término")
    ativo = models.BooleanField(default=True)

    class Meta:
        db_table = "cupom"
        ordering = ["codigo"]
        verbose_name_plural = "cupons"

    def __str__(self):
        return self.codigo

    def calcular_desconto(self, valor_compra):
        if self.tipo_desconto == "percentual":
            desconto = valor_compra * self.valor / 100
        else:
            desconto = self.valor
        return min(desconto, valor_compra).quantize(Decimal("0.01"))


# =====================================================================
# Pedidos
# =====================================================================

class Pedido(models.Model):
    TIPOS = [("balcao", "Balcão"), ("telefone", "Telefone"), ("aplicativo", "Aplicativo")]
    MODALIDADES = [("local", "Consumo no local"), ("retirada", "Retirada"), ("delivery", "Delivery")]
    STATUS = [
        ("recebido", "Recebido"),
        ("em_preparo", "Em preparo"),
        ("pronto", "Pronto"),
        ("saiu_entrega", "Saiu para entrega"),
        ("entregue", "Entregue/retirado"),
        ("cancelado", "Cancelado"),
    ]

    tipo_atendimento = models.CharField("tipo de atendimento", max_length=10, choices=TIPOS)
    modalidade = models.CharField(max_length=10, choices=MODALIDADES)
    cliente = models.ForeignKey(Cliente, on_delete=models.PROTECT, null=True, blank=True)
    mesa = models.ForeignKey(Mesa, on_delete=models.PROTECT, null=True, blank=True)
    atendente = models.ForeignKey(Funcionario, on_delete=models.PROTECT)
    observacoes = models.CharField("observações", max_length=200, blank=True)
    status = models.CharField(max_length=15, choices=STATUS, default="recebido")
    total = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    criado_em = models.DateTimeField("data", default=timezone.now)

    class Meta:
        db_table = "pedido"
        ordering = ["-criado_em"]

    def __str__(self):
        return f"Pedido {self.id}"

    def total_pago(self):
        return sum(pagamento.valor for pagamento in self.pagamento_set.all())

    def proximos_status(self):
        """Status que podem vir depois do status atual."""
        if self.status == "recebido":
            return ["em_preparo", "cancelado"]
        if self.status == "em_preparo":
            return ["pronto", "cancelado"]
        if self.status == "pronto" and self.modalidade == "delivery":
            return ["saiu_entrega", "cancelado"]
        if self.status == "pronto":
            return ["entregue", "cancelado"]
        if self.status == "saiu_entrega":
            return ["entregue"]
        return []

    @transaction.atomic
    def mudar_status(self, novo_status, usuario=None):
        """Muda o status, baixa o estoque no início do preparo e grava o histórico."""
        if novo_status not in self.proximos_status():
            raise ValueError("Essa mudança de status não é permitida.")
        if novo_status == "em_preparo":
            self.baixar_estoque()
        self.status = novo_status
        self.save()
        HistoricoStatus.objects.create(pedido=self, status=novo_status, usuario=usuario)
        # A entrega acompanha o status do pedido.
        if hasattr(self, "entrega"):
            if novo_status == "saiu_entrega":
                self.entrega.status = "em_rota"
            elif novo_status == "entregue":
                self.entrega.status = "entregue"
            elif novo_status == "cancelado":
                self.entrega.status = "cancelada"
            self.entrega.save()

    def consumo_de_ingredientes(self):
        """Quanto de cada ingrediente o pedido usa (produtos, combos e adicionais)."""
        consumo = {}
        for item in self.itempedido_set.all():
            if item.produto:
                produtos = [(item.produto, 1)]
            else:
                produtos = [(parte.produto, parte.quantidade) for parte in item.combo.itemcombo_set.all()]
            for produto, vezes in produtos:
                for receita in produto.composicaoproduto_set.all():
                    gasto = receita.quantidade * vezes * item.quantidade
                    consumo[receita.ingrediente] = consumo.get(receita.ingrediente, 0) + gasto
            for adicional in item.adicionais.all():
                if adicional.ingrediente:
                    gasto = adicional.quantidade_ingrediente * item.quantidade
                    consumo[adicional.ingrediente] = consumo.get(adicional.ingrediente, 0) + gasto
        return consumo

    def baixar_estoque(self):
        """Registra a saída dos ingredientes uma única vez por pedido."""
        if self.movimentacaoestoque_set.exists():
            return  # já foi baixado antes: não baixa de novo
        consumo = self.consumo_de_ingredientes()
        for ingrediente, quantidade in consumo.items():
            if ingrediente.quantidade_estoque < quantidade:
                raise ValueError(f"Estoque insuficiente de {ingrediente.nome}.")
        for ingrediente, quantidade in consumo.items():
            MovimentacaoEstoque.objects.create(
                ingrediente=ingrediente, tipo="saida", quantidade=quantidade, pedido=self,
                observacao=f"Pedido {self.id}",
            )


class ItemPedido(models.Model):
    """Um produto OU um combo dentro do pedido."""

    pedido = models.ForeignKey(Pedido, on_delete=models.CASCADE)
    produto = models.ForeignKey(Produto, on_delete=models.PROTECT, null=True, blank=True)
    combo = models.ForeignKey(Combo, on_delete=models.PROTECT, null=True, blank=True)
    quantidade = models.PositiveIntegerField(default=1)
    # Preço de uma unidade no momento da venda, já com variações e adicionais.
    preco_unitario = models.DecimalField("preço unitário", max_digits=8, decimal_places=2)
    observacao = models.CharField("observação", max_length=100, blank=True)
    # N:N: variações e adicionais escolhidos neste item.
    variacoes = models.ManyToManyField(Variacao, blank=True, through="ItemPedidoVariacao")
    adicionais = models.ManyToManyField(Adicional, blank=True, through="ItemPedidoAdicional")

    class Meta:
        db_table = "item_pedido"
        constraints = [
            models.CheckConstraint(condition=models.Q(quantidade__gt=0), name="item_quantidade_positiva"),
        ]

    def nome(self):
        return str(self.produto or self.combo)

    def subtotal(self):
        return self.preco_unitario * self.quantidade


class ItemPedidoVariacao(models.Model):
    item = models.ForeignKey(ItemPedido, on_delete=models.CASCADE)
    variacao = models.ForeignKey(Variacao, on_delete=models.PROTECT)

    class Meta:
        db_table = "item_pedido_variacao"


class ItemPedidoAdicional(models.Model):
    item = models.ForeignKey(ItemPedido, on_delete=models.CASCADE)
    adicional = models.ForeignKey(Adicional, on_delete=models.PROTECT)

    class Meta:
        db_table = "item_pedido_adicional"


class Pagamento(models.Model):
    FORMAS = [("dinheiro", "Dinheiro"), ("credito", "Crédito"), ("debito", "Débito"), ("pix", "Pix")]

    pedido = models.ForeignKey(Pedido, on_delete=models.CASCADE)
    forma = models.CharField(max_length=10, choices=FORMAS)
    valor = models.DecimalField(max_digits=8, decimal_places=2)

    class Meta:
        db_table = "pagamento"
        constraints = [
            models.CheckConstraint(condition=models.Q(valor__gt=0), name="pagamento_valor_positivo"),
        ]


class HistoricoStatus(models.Model):
    """Cada mudança de status vira uma nova linha; nada é apagado."""

    pedido = models.ForeignKey(Pedido, on_delete=models.CASCADE)
    status = models.CharField(max_length=15, choices=Pedido.STATUS)
    data_hora = models.DateTimeField("data e hora", default=timezone.now)
    usuario = models.ForeignKey(User, on_delete=models.SET_NULL, null=True, blank=True)

    class Meta:
        db_table = "historico_status"
        ordering = ["data_hora"]


class Entrega(models.Model):
    """Dados da entrega de um pedido de delivery (relacionamento 1:1 com Pedido)."""

    STATUS = [("aguardando", "Aguardando"), ("em_rota", "Em rota"), ("entregue", "Entregue"), ("cancelada", "Cancelada")]

    pedido = models.OneToOneField(Pedido, on_delete=models.CASCADE)
    endereco = models.ForeignKey(Endereco, on_delete=models.PROTECT, verbose_name="endereço")
    entregador = models.ForeignKey(Entregador, on_delete=models.PROTECT)
    distancia_km = models.DecimalField("distância (km)", max_digits=5, decimal_places=1, default=0)
    taxa = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    status = models.CharField(max_length=10, choices=STATUS, default="aguardando")

    class Meta:
        db_table = "entrega"
        ordering = ["-pedido__criado_em"]


class UtilizacaoCupom(models.Model):
    """Registra o uso de um cupom. Um cliente só pode usar cada cupom uma vez."""

    pedido = models.OneToOneField(Pedido, on_delete=models.CASCADE)
    cupom = models.ForeignKey(Cupom, on_delete=models.PROTECT)
    cliente = models.ForeignKey(Cliente, on_delete=models.PROTECT)
    valor_desconto = models.DecimalField("desconto", max_digits=8, decimal_places=2)

    class Meta:
        db_table = "utilizacao_cupom"
        constraints = [
            models.UniqueConstraint(fields=["cupom", "cliente"], name="cupom_uso_unico_por_cliente"),
        ]


class Avaliacao(models.Model):
    """Avaliação opcional de um pedido entregue (relacionamento 1:1)."""

    pedido = models.OneToOneField(Pedido, on_delete=models.CASCADE)
    nota = models.PositiveIntegerField(choices=[(n, str(n)) for n in range(1, 6)])
    comentario = models.TextField("comentário", blank=True)
    data = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "avaliacao"
        ordering = ["-data"]
        verbose_name = "avaliação"
        verbose_name_plural = "avaliações"
