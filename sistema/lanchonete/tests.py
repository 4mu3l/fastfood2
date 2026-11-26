"""Testes automatizados. Rodar com: python manage.py test"""
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import Group, User
from django.core.management import call_command
from django.db import IntegrityError, connection
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from .forms import atualizar_grupos
from .models import (
    Adicional, Avaliacao, Cargo, Categoria, Cliente, Combo, ComposicaoProduto, Cupom, Endereco, Entrega, Entregador,
    FaixaTaxaEntrega, Fornecedor, Funcionario, HistoricoCargo, HistoricoStatus, Ingrediente, ItemCombo,
    MovimentacaoEstoque, Pedido, Produto, Promocao, PromocaoProduto, TipoVariacao, UtilizacaoCupom, Variacao,
)

SENHA = "Teste@12345"


class BaseTeste(TestCase):
    """Cria um cenário pequeno, usado por todos os testes."""

    def setUp(self):
        fornecedor = Fornecedor.objects.create(nome="Fornecedor", telefone="1")
        self.pao = Ingrediente.objects.create(nome="Pão", unidade="un", quantidade_estoque=10, fornecedor=fornecedor)
        self.carne = Ingrediente.objects.create(nome="Carne", unidade="g", quantidade_estoque=1000, fornecedor=fornecedor)
        self.lata = Ingrediente.objects.create(nome="Lata", unidade="un", quantidade_estoque=10, fornecedor=fornecedor)
        lanches = Categoria.objects.get(nome="Lanches")
        self.burger = Produto.objects.create(nome="Burger", categoria=lanches, preco=Decimal("20.00"))
        ComposicaoProduto.objects.create(produto=self.burger, ingrediente=self.pao, quantidade=1)
        ComposicaoProduto.objects.create(produto=self.burger, ingrediente=self.carne, quantidade=150)
        self.refri = Produto.objects.create(nome="Refri", categoria=Categoria.objects.get(nome="Bebidas"), preco=Decimal("6.00"))
        ComposicaoProduto.objects.create(produto=self.refri, ingrediente=self.lata, quantidade=1)
        self.duplo = Variacao.objects.create(produto=self.burger, tipo=TipoVariacao.objects.get(nome="Tamanho"),
                                             nome="Duplo", acrescimo=Decimal("8.00"))
        self.queijo = Adicional.objects.create(nome="Queijo extra", preco=Decimal("3.00"))
        self.burger.adicionais.add(self.queijo)
        self.combo = Combo.objects.create(nome="Combo", preco=Decimal("22.00"))
        ItemCombo.objects.create(combo=self.combo, produto=self.burger)
        ItemCombo.objects.create(combo=self.combo, produto=self.refri)

        self.cliente = Cliente.objects.create(nome="Ana", telefone="9999")
        self.endereco = Endereco.objects.create(cliente=self.cliente, rua="Rua A", numero="1", bairro="Centro", cidade="Joinville")
        self.atendente = self.criar_funcionario("atendente", "Atendente")
        self.cozinheiro = self.criar_funcionario("cozinheiro", "Cozinheiro")
        self.gerente = self.criar_funcionario("gerente", "Gerente")
        self.func_entregador = self.criar_funcionario("entregador", "Entregador")
        self.entregador = Entregador.objects.create(funcionario=self.func_entregador, veiculo="moto")
        FaixaTaxaEntrega.objects.create(distancia_maxima_km=5, valor=Decimal("7.00"))
        hoje = timezone.localdate()
        self.cupom = Cupom.objects.create(codigo="DEZ", tipo_desconto="percentual", valor=10,
                                          data_inicio=hoje - timedelta(days=1), data_fim=hoje + timedelta(days=1))

    def criar_funcionario(self, login, cargo):
        usuario = User.objects.create_user(login, password=SENHA)
        funcionario = Funcionario.objects.create(nome=login, cpf=login, telefone="1", usuario=usuario)
        HistoricoCargo.objects.create(funcionario=funcionario, cargo=Cargo.objects.get(nome=cargo))
        atualizar_grupos(funcionario)
        return funcionario

    def entrar(self, funcionario):
        self.client.force_login(funcionario.usuario)

    def dados_pedido(self, pago="40.00", **extras):
        """Formulário de novo pedido: 2 burgers no balcão, para retirada, pagos no Pix."""
        dados = {
            "tipo_atendimento": "balcao", "modalidade": "retirada", "atendente": self.atendente.pk,
            "itens-TOTAL_FORMS": "1", "itens-INITIAL_FORMS": "0",
            "itens-0-produto": self.burger.pk, "itens-0-quantidade": "2",
            "pagamentos-TOTAL_FORMS": "1", "pagamentos-INITIAL_FORMS": "0",
            "pagamentos-0-forma": "pix", "pagamentos-0-valor": pago,
        }
        dados.update(extras)
        return dados

    def registrar(self, **extras):
        self.entrar(self.atendente)
        return self.client.post(reverse("pedido_novo"), self.dados_pedido(**extras))


class CadastroTeste(BaseTeste):
    def test_cliente_com_dois_enderecos(self):
        self.entrar(self.atendente)
        self.client.post(reverse("clientes_novo"), {
            "nome": "Bruno", "telefone": "8888",
            "endereco_set-TOTAL_FORMS": "2", "endereco_set-INITIAL_FORMS": "0",
            "endereco_set-0-rua": "Rua 1", "endereco_set-0-numero": "1", "endereco_set-0-bairro": "B", "endereco_set-0-cidade": "C",
            "endereco_set-1-rua": "Rua 2", "endereco_set-1-numero": "2", "endereco_set-1-bairro": "B", "endereco_set-1-cidade": "C",
        })
        self.assertEqual(Cliente.objects.get(nome="Bruno").endereco_set.count(), 2)

    def test_produto_com_ingredientes(self):
        self.entrar(self.gerente)
        self.client.post(reverse("produtos_novo"), {
            "nome": "X-Teste", "categoria": Categoria.objects.get(nome="Lanches").pk, "preco": "15.00", "disponivel": "on",
            "composicaoproduto_set-TOTAL_FORMS": "1", "composicaoproduto_set-INITIAL_FORMS": "0",
            "composicaoproduto_set-0-ingrediente": self.pao.pk, "composicaoproduto_set-0-quantidade": "1",
        })
        self.assertEqual(list(Produto.objects.get(nome="X-Teste").ingredientes.all()), [self.pao])

    def test_produto_precisa_de_ingrediente(self):
        self.entrar(self.gerente)
        self.client.post(reverse("produtos_novo"), {
            "nome": "Sem receita", "categoria": Categoria.objects.get(nome="Lanches").pk, "preco": "15.00",
            "composicaoproduto_set-TOTAL_FORMS": "0", "composicaoproduto_set-INITIAL_FORMS": "0",
        })
        self.assertFalse(Produto.objects.filter(nome="Sem receita").exists())

    def test_combo_precisa_de_dois_produtos(self):
        self.entrar(self.gerente)
        self.client.post(reverse("combos_novo"), {
            "nome": "Combo único", "preco": "10", "disponivel": "on",
            "itemcombo_set-TOTAL_FORMS": "1", "itemcombo_set-INITIAL_FORMS": "0",
            "itemcombo_set-0-produto": self.burger.pk, "itemcombo_set-0-quantidade": "1",
        })
        self.assertFalse(Combo.objects.filter(nome="Combo único").exists())

    def test_funcionario_com_dois_cargos(self):
        self.entrar(self.gerente)
        self.client.post(reverse("funcionarios_novo"), {
            "nome": "Paula", "cpf": "555", "telefone": "1", "ativo": "on", "login": "paula", "senha": SENHA,
            "historicocargo_set-TOTAL_FORMS": "2", "historicocargo_set-INITIAL_FORMS": "0",
            "historicocargo_set-0-cargo": Cargo.objects.get(nome="Atendente").pk, "historicocargo_set-0-data_inicio": "2026-01-01",
            "historicocargo_set-1-cargo": Cargo.objects.get(nome="Cozinheiro").pk, "historicocargo_set-1-data_inicio": "2026-01-01",
        })
        paula = Funcionario.objects.get(nome="Paula")
        self.assertEqual(len(paula.cargos_atuais()), 2)
        self.assertEqual(set(paula.usuario.groups.values_list("name", flat=True)), {"Atendente", "Cozinheiro"})

    def test_movimentacao_atualiza_estoque(self):
        self.entrar(self.cozinheiro)
        self.client.post(reverse("movimentacoes_novo"), {"ingrediente": self.pao.pk, "tipo": "entrada", "quantidade": "5"})
        self.pao.refresh_from_db()
        self.assertEqual(self.pao.quantidade_estoque, 15)

    def test_nao_exclui_cliente_com_pedido(self):
        self.registrar(cliente=self.cliente.pk)
        self.entrar(self.gerente)
        self.client.post(reverse("clientes_excluir", args=[self.cliente.pk]))
        self.assertTrue(Cliente.objects.filter(pk=self.cliente.pk).exists())


class PedidoTeste(BaseTeste):
    def test_criar_pedido_calcula_total_e_grava_historico(self):
        self.registrar()
        pedido = Pedido.objects.get()
        self.assertEqual(pedido.total, Decimal("40.00"))
        self.assertEqual(pedido.historicostatus_set.get().status, "recebido")

    def test_variacao_e_adicional_entram_no_preco(self):
        self.registrar(pago="62.00", **{"itens-0-variacoes": [self.duplo.pk], "itens-0-adicionais": [self.queijo.pk]})
        item = Pedido.objects.get().itempedido_set.get()
        self.assertEqual(item.preco_unitario, Decimal("31.00"))  # 20 + 8 + 3
        self.assertEqual(list(item.variacoes.all()), [self.duplo])

    def test_pedido_com_combo(self):
        self.registrar(pago="22.00", **{"itens-0-produto": "", "itens-0-combo": self.combo.pk, "itens-0-quantidade": "1"})
        self.assertEqual(Pedido.objects.get().total, Decimal("22.00"))

    def test_promocao_vigente_muda_o_preco(self):
        hoje = timezone.localdate()
        promocao = Promocao.objects.create(nome="Promo", data_inicio=hoje, data_fim=hoje)
        PromocaoProduto.objects.create(promocao=promocao, produto=self.burger, preco_promocional=Decimal("15.00"))
        self.registrar(pago="30.00")
        self.assertEqual(Pedido.objects.get().total, Decimal("30.00"))

    def test_varias_formas_de_pagamento(self):
        self.registrar(**{"pagamentos-TOTAL_FORMS": "2", "pagamentos-0-valor": "15.00",
                          "pagamentos-1-forma": "dinheiro", "pagamentos-1-valor": "25.00"})
        self.assertEqual(Pedido.objects.get().pagamento_set.count(), 2)

    def test_pagamento_diferente_do_total_e_recusado(self):
        self.registrar(pago="30.00")
        self.assertFalse(Pedido.objects.exists())

    def test_pedido_precisa_de_item(self):
        self.registrar(**{"itens-TOTAL_FORMS": "0"})
        self.assertFalse(Pedido.objects.exists())

    def test_consumo_no_local_exige_mesa(self):
        self.registrar(modalidade="local")
        self.assertFalse(Pedido.objects.exists())

    def test_produto_indisponivel_nao_entra(self):
        self.burger.disponivel = False
        self.burger.save()
        self.registrar()
        self.assertFalse(Pedido.objects.exists())

    def test_delivery_cria_entrega_com_taxa_da_faixa(self):
        self.registrar(pago="47.00", tipo_atendimento="aplicativo", modalidade="delivery", cliente=self.cliente.pk,
                       endereco=self.endereco.pk, entregador=self.entregador.pk, distancia_km="3")
        entrega = Entrega.objects.get()
        self.assertEqual(entrega.taxa, Decimal("7.00"))
        self.assertEqual(entrega.pedido.total, Decimal("47.00"))

    def test_delivery_exige_cliente_e_entregador(self):
        self.registrar(pago="47.00", modalidade="delivery", endereco=self.endereco.pk, distancia_km="3")
        self.assertFalse(Pedido.objects.exists())

    def test_cupom_da_desconto_e_so_pode_ser_usado_uma_vez(self):
        self.registrar(pago="36.00", cliente=self.cliente.pk, cupom="dez")
        self.assertEqual(UtilizacaoCupom.objects.get().valor_desconto, Decimal("4.00"))
        self.registrar(pago="36.00", cliente=self.cliente.pk, cupom="DEZ")
        self.assertEqual(Pedido.objects.count(), 1)

    def test_banco_impede_cupom_repetido(self):
        self.registrar(pago="36.00", cliente=self.cliente.pk, cupom="DEZ")
        outro = Pedido.objects.create(tipo_atendimento="balcao", modalidade="retirada", atendente=self.atendente)
        with self.assertRaises(IntegrityError):
            UtilizacaoCupom.objects.create(pedido=outro, cupom=self.cupom, cliente=self.cliente, valor_desconto=1)


class StatusEstoqueTeste(BaseTeste):
    def setUp(self):
        super().setUp()
        self.registrar()
        self.pedido = Pedido.objects.get()

    def test_cada_mudanca_de_status_gera_historico(self):
        self.pedido.mudar_status("em_preparo")
        self.pedido.mudar_status("pronto")
        status = list(self.pedido.historicostatus_set.values_list("status", flat=True))
        self.assertEqual(status, ["recebido", "em_preparo", "pronto"])

    def test_mudanca_invalida_e_recusada(self):
        with self.assertRaises(ValueError):
            self.pedido.mudar_status("entregue")
        self.assertEqual(HistoricoStatus.objects.count(), 1)

    def test_preparo_baixa_estoque_uma_unica_vez(self):
        self.pedido.mudar_status("em_preparo")
        self.pedido.baixar_estoque()  # repetir não pode descontar de novo
        self.pao.refresh_from_db()
        self.carne.refresh_from_db()
        self.assertEqual(self.pao.quantidade_estoque, 8)
        self.assertEqual(self.carne.quantidade_estoque, 700)
        self.assertEqual(MovimentacaoEstoque.objects.filter(pedido=self.pedido).count(), 2)

    def test_estoque_insuficiente_impede_preparo(self):
        self.pao.quantidade_estoque = 1
        self.pao.save()
        with self.assertRaises(ValueError):
            self.pedido.mudar_status("em_preparo")

    def test_tela_de_status_respeita_o_perfil(self):
        url = reverse("mudar_status", args=[self.pedido.pk])
        self.entrar(self.atendente)
        self.assertEqual(self.client.post(url, {"status": "em_preparo"}).status_code, 403)
        self.entrar(self.cozinheiro)
        self.client.post(url, {"status": "em_preparo"})
        self.pedido.refresh_from_db()
        self.assertEqual(self.pedido.status, "em_preparo")

    def test_avaliacao_depois_de_entregue(self):
        for status in ["em_preparo", "pronto", "entregue"]:
            self.pedido.mudar_status(status)
        self.entrar(self.atendente)
        self.client.post(reverse("avaliar", args=[self.pedido.pk]), {"nota": "5", "comentario": "Ótimo"})
        self.assertEqual(Avaliacao.objects.get().nota, 5)


class PermissaoTeste(BaseTeste):
    def test_paginas_exigem_login(self):
        resposta = self.client.get(reverse("clientes"))
        self.assertEqual(resposta.status_code, 302)
        self.assertIn(reverse("entrar"), resposta.url)

    def test_acesso_de_cada_perfil(self):
        casos = [
            (self.gerente, "funcionarios", 200), (self.atendente, "pedido_novo", 200),
            (self.atendente, "funcionarios", 403), (self.cozinheiro, "ingredientes", 200),
            (self.cozinheiro, "pedido_novo", 403), (self.func_entregador, "acompanhamento", 200),
            (self.func_entregador, "clientes", 403),
        ]
        for funcionario, rota, esperado in casos:
            self.entrar(funcionario)
            self.assertEqual(self.client.get(reverse(rota)).status_code, esperado, (funcionario.nome, rota))

    def test_todas_as_paginas_do_gerente_abrem(self):
        self.registrar()
        self.entrar(self.gerente)
        rotas = ["inicio", "relatorio", "api_graficos", "api_precos", "pedidos", "pedido_novo", "acompanhamento",
                 "entregas", "avaliacoes"]
        for cadastro in ["clientes", "mesas", "categorias", "produtos", "tipos-variacao", "variacoes", "adicionais",
                         "combos", "ingredientes", "movimentacoes", "fornecedores", "funcionarios", "cargos",
                         "entregadores", "taxas", "promocoes", "cupons"]:
            rotas += [cadastro, f"{cadastro}_novo"]
        for rota in rotas:
            self.assertEqual(self.client.get(reverse(rota)).status_code, 200, rota)
        self.assertEqual(self.client.get(reverse("pedido_detalhe", args=[Pedido.objects.get().pk])).status_code, 200)


class BancoTeste(TestCase):
    def test_usa_postgresql_com_32_tabelas(self):
        self.assertEqual(connection.vendor, "postgresql")
        tabelas = [t for t in connection.introspection.table_names() if not t.startswith(("auth_", "django_"))]
        self.assertEqual(len(tabelas), 32)

    def test_dados_iniciais(self):
        self.assertEqual(Group.objects.count(), 4)
        self.assertEqual(Categoria.objects.count(), 4)

    def test_popular_banco_nao_duplica(self):
        call_command("popular_banco", verbosity=0)
        total = Pedido.objects.count()
        call_command("popular_banco", verbosity=0)
        self.assertEqual(Pedido.objects.count(), total)
        self.assertGreater(total, 10)
