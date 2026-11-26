"""Carrega dados demonstrativos uma única vez, com pedidos reais dos últimos dias."""
import os
import random
from contextlib import contextmanager
from datetime import timedelta
from decimal import Decimal as D
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.cardapio.models import (
    Adicional, Categoria, Combo, ComposicaoProduto, ItemCombo, Produto, ProdutoAdicional, TipoVariacao, Variacao,
)
from apps.clientes.models import Cliente, Endereco
from apps.entregas.models import Entregador, FaixaTaxaEntrega
from apps.entregas.services import definir_entregador
from apps.estoque.models import Fornecedor, Ingrediente, TipoMovimentacao
from apps.estoque.services import registrar_movimentacao
from apps.funcionarios.models import Cargo, Funcionario, HistoricoCargo
from apps.funcionarios.services import sincronizar_perfis
from apps.pagamentos.services import registrar_pagamentos
from apps.pedidos.models import Avaliacao, Mesa, Modalidade, Pedido, StatusPedido as S
from apps.pedidos.services import alterar_status, criar_pedido
from apps.promocoes.models import Cupom, Promocao, PromocaoProduto, TipoDesconto

FORNECEDORES = [
    ("Padaria Pão Dourado", "12.345.678/0001-90", "(47) 3333-1001"),
    ("Frigorífico Vale Verde", "23.456.789/0001-01", "(47) 3333-1002"),
    ("Laticínios Serra Azul", "34.567.890/0001-12", "(47) 3333-1003"),
    ("Hortifruti Bom Campo", "45.678.901/0001-23", "(47) 3333-1004"),
    ("Distribuidora Sul Bebidas", "56.789.012/0001-34", "(47) 3333-1005"),
]
# nome, unidade, saldo, mínimo, índice do fornecedor
INGREDIENTES = [
    ("Pão de hambúrguer", "un", 180, 40, 0), ("Pão de hot dog", "un", 90, 20, 0),
    ("Carne bovina moída", "g", 26000, 5000, 1), ("Bacon", "g", 5200, 1000, 1),
    ("Frango desfiado", "g", 9000, 2000, 1), ("Salsicha", "un", 100, 20, 1),
    ("Queijo prato", "fatia", 320, 60, 2), ("Cheddar", "g", 3800, 800, 2),
    ("Leite", "mL", 16000, 3000, 2), ("Sorvete de creme", "g", 7000, 1500, 2),
    ("Alface", "g", 2400, 500, 3), ("Tomate", "g", 3600, 800, 3),
    ("Cebola", "g", 620, 700, 3), ("Batata congelada", "g", 22000, 4000, 3),
    ("Óleo", "mL", 12000, 2500, 4), ("Refrigerante lata", "un", 140, 30, 4),
    ("Suco de laranja", "mL", 11000, 2000, 4), ("Água mineral", "un", 8, 15, 4),
    ("Calda de chocolate", "mL", 2600, 500, 4),
]
# nome, categoria, preço, descrição, composição
PRODUTOS = [
    ("X-Burger", "Lanches", "22.90", "Pão, hambúrguer artesanal de 150 g e queijo prato.",
     [("Pão de hambúrguer", 1), ("Carne bovina moída", 150), ("Queijo prato", 1)]),
    ("X-Salada", "Lanches", "25.90", "X-Burger com alface e tomate frescos.",
     [("Pão de hambúrguer", 1), ("Carne bovina moída", 150), ("Queijo prato", 1), ("Alface", 20), ("Tomate", 40)]),
    ("X-Bacon", "Lanches", "29.90", "Hambúrguer, queijo e bacon crocante.",
     [("Pão de hambúrguer", 1), ("Carne bovina moída", 150), ("Queijo prato", 2), ("Bacon", 40)]),
    ("X-Frango", "Lanches", "26.90", "Frango desfiado temperado com queijo e salada.",
     [("Pão de hambúrguer", 1), ("Frango desfiado", 120), ("Queijo prato", 1), ("Alface", 20)]),
    ("Hot Dog Completo", "Lanches", "18.90", "Duas salsichas, cheddar e tomate.",
     [("Pão de hot dog", 1), ("Salsicha", 2), ("Cheddar", 30), ("Tomate", 30)]),
    ("Refrigerante lata", "Bebidas", "6.50", "Lata de 350 mL.", [("Refrigerante lata", 1)]),
    ("Suco de laranja", "Bebidas", "9.90", "Copo de 400 mL.", [("Suco de laranja", 400)]),
    ("Água mineral", "Bebidas", "4.00", "Garrafa de 500 mL.", [("Água mineral", 1)]),
    ("Milk-shake de creme", "Bebidas", "16.90", "Sorvete batido com leite.", [("Sorvete de creme", 200), ("Leite", 150)]),
    ("Batata frita", "Porções", "21.90", "Porção de 300 g.", [("Batata congelada", 300), ("Óleo", 60)]),
    ("Batata com cheddar e bacon", "Porções", "31.90", "Porção de 300 g gratinada.",
     [("Batata congelada", 300), ("Óleo", 60), ("Cheddar", 80), ("Bacon", 50)]),
    ("Anéis de cebola", "Porções", "19.90", "Porção crocante.", [("Cebola", 200), ("Óleo", 50)]),
    ("Sundae de chocolate", "Sobremesas", "13.90", "Sorvete com calda de chocolate.", [("Sorvete de creme", 150), ("Calda de chocolate", 40)]),
]
LANCHES_COM_OPCOES = ["X-Burger", "X-Salada", "X-Bacon"]
CLIENTES = [
    ("Ana Beatriz Souza", "(47) 99101-2001", "ana.souza@exemplo.com", "Rua das Palmeiras", "120", "Centro"),
    ("Bruno Carvalho", "(47) 99101-2002", "bruno.carvalho@exemplo.com", "Av. Beira Rio", "845", "Vila Nova"),
    ("Camila Rocha", "(47) 99101-2003", None, "Rua XV de Novembro", "33", "Centro"),
    ("Diego Martins", "(47) 99101-2004", "diego.martins@exemplo.com", "Rua João Pessoa", "507", "América"),
    ("Elisa Fernandes", "(47) 99101-2005", None, "Rua das Acácias", "78", "Glória"),
    ("Felipe Andrade", "(47) 99101-2006", "felipe.andrade@exemplo.com", "Rua Blumenau", "1290", "Atiradores"),
]
# usuário, nome, CPF, telefone, cargos
EQUIPE = [
    ("gerente", "Marina Duarte", "529.982.247-25", "(47) 98800-1001", ["Gerente", "Atendente"]),
    ("atendente", "Lucas Pereira", "111.444.777-35", "(47) 98800-1002", ["Atendente"]),
    ("atendente2", "Paula Nunes", "390.533.447-05", "(47) 98800-1003", ["Atendente"]),
    ("cozinheiro", "Rafael Lima", "191.000.000-00", "(47) 98800-1004", ["Cozinheiro"]),
    ("entregador", "Tiago Moreira", "123.456.789-09", "(47) 98800-1005", ["Entregador"]),
    ("entregador2", "Sofia Ribeiro", "987.654.321-00", "(47) 98800-1006", ["Entregador", "Atendente"]),
]


class Relogio:
    """Relógio simulado: cada registro recebe a data real em que teria ocorrido."""

    def __init__(self, inicio):
        self.atual = inicio

    def agora(self):
        self.atual += timedelta(seconds=2)
        return self.atual

    def saltar(self, minutos):
        self.atual += timedelta(minutes=minutos)


class Command(BaseCommand):
    help = "Insere dados demonstrativos sem duplicar registros."

    @contextmanager
    def no_tempo(self, inicio):
        self.relogio = Relogio(inicio)
        with mock.patch("django.utils.timezone.now", self.relogio.agora):
            yield

    def handle(self, *args, **options):
        if Funcionario.objects.filter(usuario__username="gerente").exists() or Pedido.objects.exists():
            self.stdout.write("Dados demonstrativos já existem. Nada foi alterado.")
            return
        senha = os.environ.get("DEMO_PASSWORD")
        if not senha:
            raise CommandError("Defina DEMO_PASSWORD para criar os usuários de demonstração.")
        self.aleatorio = random.Random(2026)
        self.cupons_usados = set()
        with transaction.atomic():
            with self.no_tempo(timezone.now() - timedelta(days=35)):
                self.estoque()
            self.cardapio()
            self.equipe(senha)
            self.clientes()
            self.promocoes()
            total = self.pedidos()
        self.stdout.write(self.style.SUCCESS(f"Demonstração carregada com {total} pedidos."))

    def estoque(self):
        fornecedores = [
            Fornecedor.objects.create(nome=n, cnpj=c, telefone=t, email=f"contato{i}@fornecedor.exemplo.com")
            for i, (n, c, t) in enumerate(FORNECEDORES, 1)
        ]
        self.ingredientes = {}
        for nome, unidade, saldo, minimo, fornecedor in INGREDIENTES:
            ingrediente = Ingrediente.objects.create(
                nome=nome, unidade=unidade, estoque_minimo=D(minimo), fornecedor=fornecedores[fornecedor]
            )
            # Saldo amplo para a simulação; o inventário final ajusta ao valor de exibição.
            registrar_movimentacao(ingrediente, TipoMovimentacao.ENTRADA, D(saldo) * 25, None, "Estoque inicial")
            self.ingredientes[nome] = ingrediente

    def cardapio(self):
        categorias = {c.nome: c for c in Categoria.objects.all()}
        self.produtos = {}
        for nome, categoria, preco, descricao, composicao in PRODUTOS:
            produto = Produto.objects.create(
                nome=nome, categoria=categorias[categoria], preco_base=D(preco), descricao=descricao
            )
            ComposicaoProduto.objects.bulk_create(
                ComposicaoProduto(produto=produto, ingrediente=self.ingredientes[i], quantidade=D(q))
                for i, q in composicao
            )
            self.produtos[nome] = produto
        tamanho = TipoVariacao.objects.get(nome="Tamanho")
        ponto = TipoVariacao.objects.get(nome="Ponto da carne")
        extras = [
            Adicional.objects.create(nome="Bacon extra", preco=D("5.00"), ingrediente=self.ingredientes["Bacon"], quantidade_ingrediente=D(30)),
            Adicional.objects.create(nome="Queijo extra", preco=D("3.50"), ingrediente=self.ingredientes["Queijo prato"], quantidade_ingrediente=D(1)),
            Adicional.objects.create(nome="Cheddar cremoso", preco=D("4.00"), ingrediente=self.ingredientes["Cheddar"], quantidade_ingrediente=D(30)),
        ]
        for nome in LANCHES_COM_OPCOES:
            produto = self.produtos[nome]
            for opcao, ajuste in (("Simples", "0"), ("Duplo", "9.00")):
                Variacao.objects.create(produto=produto, tipo=tamanho, nome=opcao, ajuste_preco=D(ajuste))
            for opcao in ("Ao ponto", "Bem passada", "Mal passada"):
                Variacao.objects.create(produto=produto, tipo=ponto, nome=opcao)
            for adicional in extras:
                ProdutoAdicional.objects.create(produto=produto, adicional=adicional)
        for nome, preco, itens, descricao in (
            ("Combo Clássico", "36.90", ["X-Burger", "Batata frita", "Refrigerante lata"], "Lanche, porção e bebida."),
            ("Combo Bacon", "47.90", ["X-Bacon", "Batata frita", "Milk-shake de creme"], "Para quem tem muita fome."),
        ):
            combo = Combo.objects.create(nome=nome, preco_promocional=D(preco), descricao=descricao)
            for item in itens:
                ItemCombo.objects.create(combo=combo, produto=self.produtos[item], quantidade=1)

    def equipe(self, senha):
        hoje = timezone.localdate()
        Usuario = get_user_model()
        cargos = {c.nome: c for c in Cargo.objects.all()}
        self.funcionarios = {}
        for usuario, nome, cpf, telefone, lista in EQUIPE:
            conta = Usuario.objects.create_user(usuario, f"{usuario}@saborecia.exemplo.com", senha, first_name=nome.split()[0])
            funcionario = Funcionario.objects.create(
                usuario=conta, nome=nome, cpf=cpf, telefone=telefone, email=conta.email,
                data_admissao=hoje - timedelta(days=420),
            )
            for cargo in lista:
                HistoricoCargo.objects.create(funcionario=funcionario, cargo=cargos[cargo], data_inicio=hoje - timedelta(days=200))
            sincronizar_perfis(funcionario)
            self.funcionarios[usuario] = funcionario
        HistoricoCargo.objects.create(
            funcionario=self.funcionarios["gerente"], cargo=cargos["Cozinheiro"],
            data_inicio=hoje - timedelta(days=420), data_fim=hoje - timedelta(days=201),
        )
        self.entregadores = [
            Entregador.objects.create(funcionario=self.funcionarios["entregador"], veiculo="moto", placa="QJK4E21"),
            Entregador.objects.create(funcionario=self.funcionarios["entregador2"], veiculo="bicicleta"),
        ]
        for distancia, valor in ((3, "5.00"), (6, "8.00"), (10, "12.00"), (15, "16.00")):
            FaixaTaxaEntrega.objects.create(distancia_maxima_km=D(distancia), valor=D(valor))
        self.mesas = [Mesa.objects.create(numero=n, capacidade=2 if n <= 3 else 4) for n in range(1, 11)]

    def clientes(self):
        self.clientes_demo = []
        for i, (nome, telefone, email, rua, numero, bairro) in enumerate(CLIENTES):
            cliente = Cliente.objects.create(nome=nome, telefone=telefone, email=email)
            Endereco.objects.create(
                cliente=cliente, apelido="Casa", logradouro=rua, numero=numero, bairro=bairro,
                cidade="Joinville", uf="SC", cep=f"8920{i}-100", principal=True,
            )
            self.clientes_demo.append(cliente)

    def promocoes(self):
        agora = timezone.now()
        Cupom.objects.create(codigo="BEMVINDO10", tipo_desconto=TipoDesconto.PERCENTUAL, valor=D(10), data_inicio=agora - timedelta(days=30), data_fim=agora + timedelta(days=60))
        Cupom.objects.create(codigo="FRETE5", tipo_desconto=TipoDesconto.VALOR, valor=D(5), data_inicio=agora - timedelta(days=10), data_fim=agora + timedelta(days=20))
        Cupom.objects.create(codigo="INVERNO15", tipo_desconto=TipoDesconto.PERCENTUAL, valor=D(15), data_inicio=agora - timedelta(days=120), data_fim=agora - timedelta(days=60))
        semana = Promocao.objects.create(nome="Semana do Hambúrguer", descricao="Preço especial no X-Salada e nas porções.", data_inicio=agora - timedelta(days=3), data_fim=agora + timedelta(days=4))
        PromocaoProduto.objects.create(promocao=semana, produto=self.produtos["X-Salada"], preco_promocional=D("22.90"))
        PromocaoProduto.objects.create(promocao=semana, produto=self.produtos["Anéis de cebola"], percentual_desconto=D(15))
        antiga = Promocao.objects.create(nome="Festival de Inverno", descricao="Campanha encerrada.", data_inicio=agora - timedelta(days=90), data_fim=agora - timedelta(days=75))
        PromocaoProduto.objects.create(promocao=antiga, produto=self.produtos["Milk-shake de creme"], percentual_desconto=D(20))

    def item_aleatorio(self):
        sorte = self.aleatorio
        nome = sorte.choices(list(self.produtos), weights=[9, 7, 8, 4, 4, 9, 4, 2, 3, 7, 3, 2, 3])[0]
        produto = self.produtos[nome]
        item = {"produto": produto.pk, "quantidade": sorte.choice([1, 1, 1, 2]), "variacoes": [], "adicionais": []}
        if nome in LANCHES_COM_OPCOES:
            tipos = {}
            for variacao in produto.variacoes.all():
                tipos.setdefault(variacao.tipo_id, []).append(variacao.pk)
            item["variacoes"] = [sorte.choice(v) for v in tipos.values()]
            if sorte.random() < .35:
                item["adicionais"] = [{"id": sorte.choice(list(produto.adicionais.values_list("pk", flat=True))), "quantidade": 1}]
            if sorte.random() < .25:
                item["observacao"] = sorte.choice(["Sem cebola", "Sem tomate", "Capricha no molho"])
        return item

    def montar_pedido(self):
        sorte = self.aleatorio
        tipo, modalidade = sorte.choices(
            [("balcao", "local"), ("balcao", "retirada"), ("telefone", "retirada"), ("telefone", "delivery"), ("aplicativo", "delivery"), ("aplicativo", "retirada")],
            weights=[34, 12, 8, 14, 24, 8],
        )[0]
        atendente = sorte.choice([self.funcionarios[n] for n in ("atendente", "atendente", "atendente2", "gerente")])
        dados = {
            "tipo_atendimento": tipo, "modalidade": modalidade, "atendente": atendente.pk,
            "itens": [self.item_aleatorio() for _ in range(sorte.randint(1, 3))],
        }
        if sorte.random() < .2:
            dados["itens"].append({"combo": sorte.choice(list(Combo.objects.values_list("pk", flat=True))), "quantidade": 1})
        if modalidade == "local":
            dados["mesa"] = sorte.choice(self.mesas).pk
        if modalidade == "delivery" or tipo == "aplicativo" or sorte.random() < .3:
            cliente = sorte.choice(self.clientes_demo)
            dados["cliente"] = cliente.pk
            if modalidade == "delivery":
                distancia = D(str(round(sorte.uniform(1, 9), 1)))
                dados["entrega"] = {"endereco": cliente.enderecos.first().pk, "distancia_km": str(distancia)}
            if cliente.pk not in self.cupons_usados and sorte.random() < .2:
                self.cupons_usados.add(cliente.pk)
                dados["cupom"] = "BEMVINDO10"
        return dados

    def avancar(self, pedido, destino, usuario):
        caminho = [S.EM_PREPARO, S.PRONTO]
        if pedido.modalidade == Modalidade.DELIVERY:
            caminho.append(S.SAIU_ENTREGA)
        caminho.append(S.CONCLUIDO)
        for status in caminho:
            if status == S.SAIU_ENTREGA:
                definir_entregador(pedido.entrega, self.aleatorio.choice(self.entregadores))
            if status == S.CONCLUIDO:
                formas = ["pix", "credito", "debito", "dinheiro"]
                total = pedido.valor_total
                if self.aleatorio.random() < .25 and total > 20:
                    parte = (total / 2).quantize(D("0.01"))
                    registrar_pagamentos(pedido, [{"forma": "dinheiro", "valor": str(parte)}, {"forma": "pix", "valor": str(total - parte)}], usuario)
                else:
                    registrar_pagamentos(pedido, [{"forma": self.aleatorio.choice(formas), "valor": str(total)}], usuario)
            self.relogio.saltar(self.aleatorio.randint(4, 11))
            pedido = alterar_status(pedido, status, usuario)
            if status == destino:
                break
        return pedido

    def pedidos(self):
        sorte = self.aleatorio
        agora = timezone.now()
        gerente = self.funcionarios["gerente"].usuario
        total = 0
        for dias in range(29, 0, -1):
            for _ in range(sorte.randint(2, 5)):
                base = timezone.localtime(agora - timedelta(days=dias))
                momento = base.replace(hour=sorte.randint(11, 21), minute=sorte.randint(0, 59))
                with self.no_tempo(momento):
                    pedido = criar_pedido(self.montar_pedido(), gerente)
                    if sorte.random() < .08:
                        self.relogio.saltar(6)
                        alterar_status(pedido, S.CANCELADO, gerente, "Desistência do cliente")
                    else:
                        pedido = self.avancar(pedido, S.CONCLUIDO, gerente)
                        if sorte.random() < .4:
                            Avaliacao.objects.create(
                                pedido=pedido, nota=sorte.choice([3, 4, 4, 5, 5, 5]),
                                comentario=sorte.choice(["", "Muito bom!", "Chegou quentinho.", "Atendimento excelente."]),
                            )
                total += 1
        destinos = [S.CONCLUIDO, S.CONCLUIDO, S.CONCLUIDO, S.PRONTO, S.PRONTO, S.EM_PREPARO, S.EM_PREPARO, None, None]
        for indice, destino in enumerate(destinos):
            with self.no_tempo(agora - timedelta(minutes=105 - indice * 10)):
                pedido = criar_pedido(self.montar_pedido(), gerente)
                if destino:
                    self.avancar(pedido, destino, gerente)
            total += 1
        with self.no_tempo(agora - timedelta(minutes=5)):
            entrega_ativa = Pedido.objects.filter(modalidade=Modalidade.DELIVERY, status=S.PRONTO).first()
            if entrega_ativa:
                definir_entregador(entrega_ativa.entrega, self.entregadores[0])
                alterar_status(entrega_ativa, S.SAIU_ENTREGA, gerente)
        self.inventario()
        return total

    def inventario(self):
        """Ajusta os saldos aos valores de exibição, mantendo dois alertas de estoque."""
        for nome, _, saldo, _, _ in INGREDIENTES:
            ingrediente = Ingrediente.objects.get(nome=nome)
            diferenca = D(saldo) - ingrediente.quantidade_estoque
            if diferenca > 0:
                registrar_movimentacao(ingrediente, TipoMovimentacao.ENTRADA, diferenca, None, "Reposição do fornecedor")
            elif diferenca < 0:
                registrar_movimentacao(ingrediente, TipoMovimentacao.AJUSTE_SAIDA, -diferenca, None, "Ajuste de inventário")
