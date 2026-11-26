"""Cria dados de exemplo para demonstração. Uso: python manage.py popular_banco

Só roda se o banco ainda estiver sem produtos, para não duplicar nada.
"""
import os
import random
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import Group, User
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from lanchonete.models import (
    Adicional, Avaliacao, Cargo, Categoria, Cliente, Combo, ComposicaoProduto, Cupom, Endereco, Entrega,
    Entregador, FaixaTaxaEntrega, Fornecedor, Funcionario, HistoricoCargo, HistoricoStatus, Ingrediente,
    ItemCombo, ItemPedido, Mesa, MovimentacaoEstoque, Pagamento, Pedido, Produto, Promocao, PromocaoProduto,
    TipoVariacao, UtilizacaoCupom, Variacao,
)

FORNECEDORES = ["Padaria Pão Dourado", "Frigorífico Vale Verde", "Laticínios Serra Azul", "Distribuidora Sul"]

# nome, unidade, estoque inicial, estoque mínimo, fornecedor
INGREDIENTES = [
    ("Pão de hambúrguer", "un", 200, 30, 0),
    ("Carne", "g", 30000, 4000, 1),
    ("Bacon", "g", 5000, 800, 1),
    ("Queijo", "un", 300, 40, 2),
    ("Alface", "g", 2000, 300, 3),
    ("Tomate", "g", 1500, 900, 3),
    ("Batata", "g", 20000, 3000, 3),
    ("Refrigerante lata", "un", 60, 30, 3),
    ("Sorvete", "g", 6000, 1000, 2),
]

# nome, categoria, preço, receita
PRODUTOS = [
    ("X-Burger", "Lanches", "22.90", [("Pão de hambúrguer", 1), ("Carne", 150), ("Queijo", 1)]),
    ("X-Salada", "Lanches", "25.90", [("Pão de hambúrguer", 1), ("Carne", 150), ("Queijo", 1), ("Alface", 20), ("Tomate", 30)]),
    ("X-Bacon", "Lanches", "29.90", [("Pão de hambúrguer", 1), ("Carne", 150), ("Queijo", 1), ("Bacon", 40)]),
    ("Batata frita", "Porções", "19.90", [("Batata", 300)]),
    ("Refrigerante", "Bebidas", "6.50", [("Refrigerante lata", 1)]),
    ("Sorvete", "Sobremesas", "12.00", [("Sorvete", 150)]),
]

# login, nome, CPF, cargos
EQUIPE = [
    ("gerente", "Marina Duarte", "111.111.111-11", ["Gerente", "Atendente"]),
    ("atendente", "Lucas Pereira", "222.222.222-22", ["Atendente"]),
    ("cozinheiro", "Rafael Lima", "333.333.333-33", ["Cozinheiro"]),
    ("entregador", "Tiago Moreira", "444.444.444-44", ["Entregador"]),
]

CLIENTES = [
    ("Ana Souza", "(47) 99101-2001", "Rua das Palmeiras", "120", "Centro"),
    ("Bruno Carvalho", "(47) 99101-2002", "Av. Beira Rio", "845", "Vila Nova"),
    ("Camila Rocha", "(47) 99101-2003", "Rua XV de Novembro", "33", "Centro"),
    ("Diego Martins", "(47) 99101-2004", "Rua João Pessoa", "507", "América"),
]

# Sequência de status de cada modalidade.
CAMINHO = {
    "local": ["recebido", "em_preparo", "pronto", "entregue"],
    "retirada": ["recebido", "em_preparo", "pronto", "entregue"],
    "delivery": ["recebido", "em_preparo", "pronto", "saiu_entrega", "entregue"],
}


class Command(BaseCommand):
    help = "Cria dados de exemplo (somente se o banco estiver vazio)."

    @transaction.atomic
    def handle(self, *args, **options):
        if Produto.objects.exists():
            self.stdout.write("O banco já tem dados. Nada foi criado.")
            return
        self.sorteio = random.Random(2026)
        self.criar_estoque()
        self.criar_cardapio()
        self.criar_equipe()
        self.criar_clientes()
        self.criar_promocoes()
        total = self.criar_pedidos()
        self.stdout.write(self.style.SUCCESS(f"Dados de exemplo criados: {total} pedidos."))

    def criar_estoque(self):
        fornecedores = [Fornecedor.objects.create(nome=nome, telefone="(47) 3333-0000") for nome in FORNECEDORES]
        self.ingredientes = {}
        for nome, unidade, estoque, minimo, fornecedor in INGREDIENTES:
            ingrediente = Ingrediente.objects.create(nome=nome, unidade=unidade, estoque_minimo=minimo,
                                                     fornecedor=fornecedores[fornecedor])
            # A entrada inicial fica registrada no histórico do estoque.
            MovimentacaoEstoque.objects.create(ingrediente=ingrediente, tipo="entrada", quantidade=estoque,
                                               observacao="Estoque inicial", data=timezone.now() - timedelta(days=10))
            self.ingredientes[nome] = ingrediente

    def criar_cardapio(self):
        bacon = Adicional.objects.create(nome="Bacon extra", preco=Decimal("5.00"),
                                         ingrediente=self.ingredientes["Bacon"], quantidade_ingrediente=30)
        queijo = Adicional.objects.create(nome="Queijo extra", preco=Decimal("3.50"),
                                          ingrediente=self.ingredientes["Queijo"], quantidade_ingrediente=1)
        tamanho = TipoVariacao.objects.get(nome="Tamanho")
        ponto = TipoVariacao.objects.get(nome="Ponto da carne")
        self.produtos = {}
        for nome, categoria, preco, receita in PRODUTOS:
            produto = Produto.objects.create(nome=nome, categoria=Categoria.objects.get(nome=categoria), preco=Decimal(preco))
            for ingrediente, quantidade in receita:
                ComposicaoProduto.objects.create(produto=produto, ingrediente=self.ingredientes[ingrediente], quantidade=quantidade)
            if categoria == "Lanches":
                produto.adicionais.set([bacon, queijo])
                Variacao.objects.create(produto=produto, tipo=tamanho, nome="Simples")
                Variacao.objects.create(produto=produto, tipo=tamanho, nome="Duplo", acrescimo=Decimal("8.00"))
                Variacao.objects.create(produto=produto, tipo=ponto, nome="Ao ponto")
                Variacao.objects.create(produto=produto, tipo=ponto, nome="Bem passado")
            self.produtos[nome] = produto
        combo = Combo.objects.create(nome="Combo Clássico", preco=Decimal("39.90"), descricao="X-Burger, batata e refrigerante.")
        for nome in ["X-Burger", "Batata frita", "Refrigerante"]:
            ItemCombo.objects.create(combo=combo, produto=self.produtos[nome])
        self.combo = combo

    def criar_equipe(self):
        senha = os.environ.get("DEMO_PASSWORD", "Sabor@Demo2026")
        Cargo.objects.filter(nome="Atendente").update(percentual_comissao=Decimal("2"))
        self.equipe = {}
        for login, nome, cpf, cargos in EQUIPE:
            usuario = User.objects.create_user(login, password=senha)
            usuario.groups.set(Group.objects.filter(name__in=cargos))
            funcionario = Funcionario.objects.create(nome=nome, cpf=cpf, telefone="(47) 98800-0000", usuario=usuario)
            for cargo in cargos:
                HistoricoCargo.objects.create(funcionario=funcionario, cargo=Cargo.objects.get(nome=cargo),
                                              data_inicio=timezone.localdate() - timedelta(days=180))
            self.equipe[login] = funcionario
        self.entregador = Entregador.objects.create(funcionario=self.equipe["entregador"], veiculo="moto", placa="QJK4E21")
        for distancia, valor in [(3, "5.00"), (6, "8.00"), (10, "12.00")]:
            FaixaTaxaEntrega.objects.create(distancia_maxima_km=distancia, valor=Decimal(valor))
        self.mesas = [Mesa.objects.create(numero=numero) for numero in range(1, 7)]

    def criar_clientes(self):
        self.clientes = []
        for nome, telefone, rua, numero, bairro in CLIENTES:
            cliente = Cliente.objects.create(nome=nome, telefone=telefone)
            Endereco.objects.create(cliente=cliente, rua=rua, numero=numero, bairro=bairro, cidade="Joinville", principal=True)
            self.clientes.append(cliente)

    def criar_promocoes(self):
        hoje = timezone.localdate()
        vigente = Promocao.objects.create(nome="Semana do X-Salada", data_inicio=hoje - timedelta(days=2),
                                          data_fim=hoje + timedelta(days=5))
        PromocaoProduto.objects.create(promocao=vigente, produto=self.produtos["X-Salada"], preco_promocional=Decimal("22.90"))
        encerrada = Promocao.objects.create(nome="Festival do Sorvete", data_inicio=hoje - timedelta(days=60),
                                            data_fim=hoje - timedelta(days=45))
        PromocaoProduto.objects.create(promocao=encerrada, produto=self.produtos["Sorvete"], preco_promocional=Decimal("9.90"))
        self.cupom = Cupom.objects.create(codigo="BEMVINDO10", tipo_desconto="percentual", valor=10,
                                          data_inicio=hoje - timedelta(days=30), data_fim=hoje + timedelta(days=30))
        Cupom.objects.create(codigo="FRETE5", tipo_desconto="valor", valor=5,
                             data_inicio=hoje - timedelta(days=30), data_fim=hoje + timedelta(days=30))

    def criar_pedidos(self):
        agora = timezone.now()
        total = 0
        # Pedidos já entregues nos últimos 7 dias.
        for dias_atras in range(7, 0, -1):
            for _ in range(self.sorteio.randint(3, 5)):
                self.criar_pedido(agora - timedelta(days=dias_atras, hours=self.sorteio.randint(0, 8)), "entregue")
                total += 1
        # Pedidos de hoje, em andamento.
        for minutos, status in [(80, "entregue"), (50, "saiu_entrega"), (35, "pronto"), (20, "em_preparo"), (5, "recebido")]:
            self.criar_pedido(agora - timedelta(minutes=minutos), status)
            total += 1
        return total

    def criar_pedido(self, momento, status_final):
        sorteio = self.sorteio
        modalidade = "delivery" if status_final == "saiu_entrega" else sorteio.choice(["local", "retirada", "delivery"])
        pedido = Pedido(modalidade=modalidade, atendente=sorteio.choice([self.equipe["gerente"], self.equipe["atendente"]]),
                        criado_em=momento, status=status_final)
        if modalidade == "local":
            pedido.tipo_atendimento, pedido.mesa = "balcao", sorteio.choice(self.mesas)
        else:
            pedido.tipo_atendimento, pedido.cliente = sorteio.choice(["telefone", "aplicativo"]), sorteio.choice(self.clientes)
        pedido.save()

        subtotal = Decimal("0")
        for produto in sorteio.sample(list(self.produtos.values()), sorteio.randint(1, 2)):
            variacoes = list(produto.variacao_set.filter(nome__in=[sorteio.choice(["Simples", "Duplo"]), "Ao ponto"]))
            adicionais = list(produto.adicionais.all()[:1]) if sorteio.random() < 0.3 else []
            preco = produto.preco_atual() + sum(v.acrescimo for v in variacoes) + sum(a.preco for a in adicionais)
            item = ItemPedido.objects.create(pedido=pedido, produto=produto, quantidade=sorteio.randint(1, 2), preco_unitario=preco)
            item.variacoes.set(variacoes)
            item.adicionais.set(adicionais)
            subtotal += item.subtotal()
        if sorteio.random() < 0.25:
            item = ItemPedido.objects.create(pedido=pedido, combo=self.combo, quantidade=1, preco_unitario=self.combo.preco)
            subtotal += item.subtotal()

        desconto = Decimal("0")
        if pedido.cliente and not UtilizacaoCupom.objects.filter(cupom=self.cupom, cliente=pedido.cliente).exists():
            desconto = self.cupom.calcular_desconto(subtotal)
            UtilizacaoCupom.objects.create(pedido=pedido, cupom=self.cupom, cliente=pedido.cliente, valor_desconto=desconto)
        taxa = Decimal("0")
        if modalidade == "delivery":
            taxa = Decimal("8.00")
            Entrega.objects.create(pedido=pedido, endereco=pedido.cliente.endereco_set.first(), entregador=self.entregador,
                                   distancia_km=Decimal("4.5"), taxa=taxa,
                                   status={"saiu_entrega": "em_rota", "entregue": "entregue"}.get(status_final, "aguardando"))
        pedido.total = subtotal - desconto + taxa
        pedido.save()
        Pagamento.objects.create(pedido=pedido, forma=sorteio.choice(["dinheiro", "credito", "debito", "pix"]), valor=pedido.total)

        caminho = CAMINHO[modalidade]
        for posicao, status in enumerate(caminho[: caminho.index(status_final) + 1]):
            HistoricoStatus.objects.create(pedido=pedido, status=status, data_hora=momento + timedelta(minutes=8 * posicao))
        if status_final != "recebido":
            pedido.baixar_estoque()
            pedido.movimentacaoestoque_set.update(data=momento + timedelta(minutes=8))
        if status_final == "entregue" and sorteio.random() < 0.4:
            Avaliacao.objects.create(pedido=pedido, nota=sorteio.choice([4, 5, 5]), comentario="Muito bom!",
                                     data=momento + timedelta(hours=1))
