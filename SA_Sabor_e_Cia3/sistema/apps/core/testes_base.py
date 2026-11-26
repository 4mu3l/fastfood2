"""Cenário mínimo reutilizado pelos testes automatizados."""
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone

from apps.cardapio.models import (
    Adicional, Categoria, Combo, ComposicaoProduto, ItemCombo, Produto, ProdutoAdicional, TipoVariacao, Variacao,
)
from apps.clientes.models import Cliente, Endereco
from apps.entregas.models import Entregador, FaixaTaxaEntrega
from apps.estoque.models import Fornecedor, Ingrediente
from apps.funcionarios.models import Cargo, Funcionario, HistoricoCargo
from apps.funcionarios.services import sincronizar_perfis
from apps.pedidos.models import Mesa
from apps.promocoes.models import Cupom, TipoDesconto

SENHA = "Teste@Sabor2026"
CPFS = ["529.982.247-25", "111.444.777-35", "390.533.447-05", "123.456.789-09"]


class CenarioTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.fornecedor = Fornecedor.objects.create(nome="Fornecedor Teste", telefone="(47) 3333-0000")
        cls.pao = cls._ingrediente("Pão", "un", 100)
        cls.carne = cls._ingrediente("Carne", "g", 10000)
        cls.queijo = cls._ingrediente("Queijo", "fatia", 100)
        cls.bacon = cls._ingrediente("Bacon", "g", 1000)
        cls.refri = cls._ingrediente("Refri", "un", 50)

        cls.lanches = Categoria.objects.get(nome="Lanches")
        cls.bebidas = Categoria.objects.get(nome="Bebidas")
        cls.burger = Produto.objects.create(nome="Burger", categoria=cls.lanches, preco_base=Decimal("20.00"))
        for ingrediente, quantidade in ((cls.pao, 1), (cls.carne, 150), (cls.queijo, 1)):
            ComposicaoProduto.objects.create(produto=cls.burger, ingrediente=ingrediente, quantidade=quantidade)
        cls.refrigerante = Produto.objects.create(nome="Refrigerante", categoria=cls.bebidas, preco_base=Decimal("6.00"))
        ComposicaoProduto.objects.create(produto=cls.refrigerante, ingrediente=cls.refri, quantidade=1)

        cls.tamanho = TipoVariacao.objects.get(nome="Tamanho")
        cls.simples = Variacao.objects.create(produto=cls.burger, tipo=cls.tamanho, nome="Simples")
        cls.duplo = Variacao.objects.create(produto=cls.burger, tipo=cls.tamanho, nome="Duplo", ajuste_preco=Decimal("8.00"))
        cls.adicional_bacon = Adicional.objects.create(
            nome="Bacon extra", preco=Decimal("5.00"), ingrediente=cls.bacon, quantidade_ingrediente=30
        )
        ProdutoAdicional.objects.create(produto=cls.burger, adicional=cls.adicional_bacon)
        cls.combo = Combo.objects.create(nome="Combo Teste", preco_promocional=Decimal("23.00"))
        ItemCombo.objects.create(combo=cls.combo, produto=cls.burger, quantidade=1)
        ItemCombo.objects.create(combo=cls.combo, produto=cls.refrigerante, quantidade=1)

        cls.gerente = cls._funcionario("gerente", "Gerente", 0)
        cls.atendente = cls._funcionario("atendente", "Atendente", 1)
        cls.cozinheiro = cls._funcionario("cozinheiro", "Cozinheiro", 2)
        cls.func_entregador = cls._funcionario("entregador", "Entregador", 3)
        cls.entregador = Entregador.objects.create(funcionario=cls.func_entregador, veiculo="moto", placa="ABC1D23")

        cls.cliente = Cliente.objects.create(nome="Cliente Teste", telefone="(47) 99999-0001")
        cls.endereco = Endereco.objects.create(
            cliente=cls.cliente, logradouro="Rua A", numero="10", bairro="Centro",
            cidade="Joinville", uf="SC", cep="89200-000", principal=True,
        )
        cls.mesa = Mesa.objects.create(numero=1)
        FaixaTaxaEntrega.objects.create(distancia_maxima_km=5, valor=Decimal("7.00"))
        agora = timezone.now()
        cls.cupom = Cupom.objects.create(
            codigo="DEZ", tipo_desconto=TipoDesconto.PERCENTUAL, valor=10,
            data_inicio=agora - timedelta(days=1), data_fim=agora + timedelta(days=1),
        )

    @classmethod
    def _ingrediente(cls, nome, unidade, saldo):
        return Ingrediente.objects.create(
            nome=nome, unidade=unidade, quantidade_estoque=saldo, estoque_minimo=1, fornecedor=cls.fornecedor
        )

    @classmethod
    def _funcionario(cls, usuario, cargo, indice):
        conta = get_user_model().objects.create_user(usuario, password=SENHA)
        funcionario = Funcionario.objects.create(
            usuario=conta, nome=usuario.title(), cpf=CPFS[indice], telefone="(47) 98888-0000"
        )
        HistoricoCargo.objects.create(
            funcionario=funcionario, cargo=Cargo.objects.get(nome=cargo),
            data_inicio=timezone.localdate() - timedelta(days=30),
        )
        sincronizar_perfis(funcionario)
        return funcionario

    def dados_pedido(self, **extras):
        dados = {
            "tipo_atendimento": "balcao", "modalidade": "retirada", "atendente": self.atendente.pk,
            "itens": [{"produto": self.burger.pk, "quantidade": 1, "variacoes": [self.simples.pk]}],
        }
        dados.update(extras)
        return dados

    def dados_delivery(self, **extras):
        return self.dados_pedido(
            tipo_atendimento="aplicativo", modalidade="delivery", cliente=self.cliente.pk,
            entrega={"endereco": self.endereco.pk, "distancia_km": "3"}, **extras,
        )

    def usuario(self, funcionario):
        return get_user_model().objects.get(pk=funcionario.usuario_id)
