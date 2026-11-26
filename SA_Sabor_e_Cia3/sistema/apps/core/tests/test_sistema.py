import os
from io import BytesIO, StringIO
from tempfile import TemporaryDirectory
from unittest import skipUnless

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import IntegrityError, connection, transaction
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image

from apps.cardapio.models import Categoria, Produto
from apps.clientes.models import Cliente, Endereco
from apps.core.testes_base import SENHA, CenarioTestCase
from apps.entregas.models import Entrega
from apps.estoque.models import Ingrediente, MovimentacaoEstoque, TipoMovimentacao
from apps.estoque.services import registrar_movimentacao
from apps.funcionarios.models import Funcionario
from apps.pedidos.models import Pedido
from apps.pedidos.services import criar_pedido


def formset(prefixo, total=0, iniciais=0):
    return {f"{prefixo}-TOTAL_FORMS": total, f"{prefixo}-INITIAL_FORMS": iniciais,
            f"{prefixo}-MIN_NUM_FORMS": 0, f"{prefixo}-MAX_NUM_FORMS": 1000}


class ClienteTests(CenarioTestCase):
    def setUp(self):
        self.client.force_login(self.usuario(self.gerente))

    def dados_endereco(self, **extras):
        dados = {
            **formset("enderecos", 1), "enderecos-0-logradouro": "Rua B", "enderecos-0-numero": "5",
            "enderecos-0-bairro": "Centro", "enderecos-0-cidade": "Joinville", "enderecos-0-uf": "sc",
            "enderecos-0-cep": "89200-100", "enderecos-0-principal": "on",
        }
        dados.update(extras)
        return dados

    def test_cadastra_cliente_com_endereco(self):
        resposta = self.client.post(reverse("clientes:cliente_novo"), {
            "nome": "Nova Pessoa", "telefone": "(47) 99999-1234", "email": "NOVA@exemplo.com", **self.dados_endereco(),
        })
        self.assertRedirects(resposta, reverse("clientes:cliente_lista"))
        cliente = Cliente.objects.get(nome="Nova Pessoa")
        self.assertEqual(cliente.email, "nova@exemplo.com")
        self.assertEqual(cliente.enderecos.get().uf, "SC")

    def test_telefone_invalido_e_rejeitado(self):
        resposta = self.client.post(reverse("clientes:cliente_novo"), {"nome": "X", "telefone": "abc", **formset("enderecos")})
        self.assertEqual(resposta.status_code, 200)
        self.assertFalse(Cliente.objects.filter(nome="X").exists())

    def test_cliente_com_pedido_nao_e_excluido(self):
        criar_pedido(self.dados_pedido(cliente=self.cliente.pk))
        self.client.post(reverse("clientes:cliente_excluir", args=[self.cliente.pk]))
        self.assertTrue(Cliente.objects.filter(pk=self.cliente.pk).exists())

    def test_historico_de_pedidos_do_cliente(self):
        pedido = criar_pedido(self.dados_pedido(cliente=self.cliente.pk))
        resposta = self.client.get(reverse("clientes:cliente_detalhe", args=[self.cliente.pk]))
        self.assertContains(resposta, pedido.codigo)

    def test_editar_endereco_usado_preserva_a_entrega(self):
        pedido = criar_pedido(self.dados_delivery())
        self.client.post(reverse("clientes:cliente_editar", args=[self.cliente.pk]), {
            "nome": self.cliente.nome, "telefone": self.cliente.telefone,
            **self.dados_endereco(**{
                "enderecos-INITIAL_FORMS": 1, "enderecos-0-id": self.endereco.pk,
                "enderecos-0-cliente": self.cliente.pk, "enderecos-0-logradouro": "Rua Nova",
            }),
        })
        entrega = Entrega.objects.get(pedido=pedido)
        self.assertEqual(entrega.endereco.logradouro, "Rua A")
        self.assertFalse(entrega.endereco.ativo)
        self.assertEqual(self.cliente.enderecos_ativos.get().logradouro, "Rua Nova")


class ProdutoTests(CenarioTestCase):
    def setUp(self):
        self.client.force_login(self.usuario(self.gerente))

    def dados(self, **extras):
        dados = {
            "nome": "Novo Lanche", "categoria": self.lanches.pk, "preco_base": "19.90", "disponivel": "on",
            **formset("composicao", 1), "composicao-0-ingrediente": self.pao.pk, "composicao-0-quantidade": "1",
        }
        dados.update(extras)
        return dados

    def test_cadastra_produto_com_composicao(self):
        self.assertRedirects(self.client.post(reverse("cardapio:produto_novo"), self.dados()), reverse("cardapio:produto_lista"))
        produto = Produto.objects.get(nome="Novo Lanche")
        self.assertEqual(list(produto.ingredientes.all()), [self.pao])

    def test_envia_imagem_do_produto(self):
        arquivo = BytesIO()
        Image.new("RGB", (8, 8), "#F59E0B").save(arquivo, "PNG")
        imagem = SimpleUploadedFile("lanche.png", arquivo.getvalue(), content_type="image/png")
        with TemporaryDirectory() as pasta, override_settings(MEDIA_ROOT=pasta):
            self.client.post(reverse("cardapio:produto_novo"), self.dados(imagem=imagem))
            produto = Produto.objects.get(nome="Novo Lanche")
            self.assertTrue(produto.imagem.storage.exists(produto.imagem.name))
            produto.imagem.close()

    def test_arquivo_invalido_nao_e_aceito_como_imagem(self):
        arquivo = SimpleUploadedFile("falso.png", b"nao e imagem", content_type="image/png")
        resposta = self.client.post(reverse("cardapio:produto_novo"), self.dados(imagem=arquivo))
        self.assertEqual(resposta.status_code, 200)
        self.assertFalse(Produto.objects.filter(nome="Novo Lanche").exists())

    def test_produto_exige_ingrediente(self):
        resposta = self.client.post(reverse("cardapio:produto_novo"), self.dados(**formset("composicao")))
        self.assertEqual(resposta.status_code, 200)
        self.assertFalse(Produto.objects.filter(nome="Novo Lanche").exists())

    def test_ingrediente_compartilhado_entre_produtos(self):
        self.client.post(reverse("cardapio:produto_novo"), self.dados())
        self.assertEqual(self.pao.produtos.count(), 2)

    def test_ingrediente_em_uso_nao_e_excluido(self):
        self.client.post(reverse("estoque:ingrediente_excluir", args=[self.pao.pk]))
        self.assertTrue(Ingrediente.objects.filter(pk=self.pao.pk).exists())

    def test_produto_vendido_nao_e_excluido(self):
        criar_pedido(self.dados_pedido())
        self.client.post(reverse("cardapio:produto_excluir", args=[self.burger.pk]))
        self.assertTrue(Produto.objects.filter(pk=self.burger.pk).exists())

    def test_combo_exige_dois_produtos(self):
        resposta = self.client.post(reverse("cardapio:combo_novo"), {
            "nome": "Combo Único", "preco_promocional": "10", "disponivel": "on",
            **formset("itens", 1), "itens-0-produto": self.burger.pk, "itens-0-quantidade": "1",
        })
        self.assertContains(resposta, "pelo menos")

    def test_combo_precisa_ser_mais_barato(self):
        resposta = self.client.post(reverse("cardapio:combo_novo"), {
            "nome": "Combo Caro", "preco_promocional": "99", "disponivel": "on", **formset("itens", 2),
            "itens-0-produto": self.burger.pk, "itens-0-quantidade": "1",
            "itens-1-produto": self.refrigerante.pk, "itens-1-quantidade": "1",
        })
        self.assertContains(resposta, "menor que a soma")


class MovimentacaoTests(CenarioTestCase):
    def test_entrada_e_saida_atualizam_saldo(self):
        registrar_movimentacao(self.pao, TipoMovimentacao.ENTRADA, 10)
        movimento = registrar_movimentacao(self.pao, TipoMovimentacao.PERDA, 5)
        self.assertEqual(movimento.saldo_apos, 105)

    def test_saldo_nao_fica_negativo(self):
        from django.core.exceptions import ValidationError

        with self.assertRaisesMessage(ValidationError, "Saldo insuficiente"):
            registrar_movimentacao(self.pao, TipoMovimentacao.PERDA, 101)

    def test_movimentacao_e_imutavel_no_banco(self):
        movimento = registrar_movimentacao(self.pao, TipoMovimentacao.ENTRADA, 1)
        with self.assertRaises(IntegrityError), transaction.atomic():
            MovimentacaoEstoque.objects.filter(pk=movimento.pk).update(quantidade=9)

    def test_tela_registra_movimentacao(self):
        self.client.force_login(self.usuario(self.cozinheiro))
        self.client.post(reverse("estoque:movimentacao_novo"), {"ingrediente": self.pao.pk, "tipo": "entrada", "quantidade": "4"})
        self.pao.refresh_from_db()
        self.assertEqual(self.pao.quantidade_estoque, 104)


class PermissaoTests(CenarioTestCase):
    def status(self, funcionario, rota, *args):
        self.client.force_login(self.usuario(funcionario))
        return self.client.get(reverse(rota, args=args)).status_code

    def test_paginas_exigem_login(self):
        for rota in ("core:dashboard", "clientes:cliente_lista", "pedidos:novo", "estoque:ingrediente_lista"):
            resposta = self.client.get(reverse(rota))
            self.assertEqual(resposta.status_code, 302, rota)
            self.assertIn(reverse("core:login"), resposta.url)

    def test_login_e_logout(self):
        self.assertTrue(self.client.post(reverse("core:login"), {"username": "gerente", "password": SENHA}).status_code == 302)
        self.assertEqual(self.client.get(reverse("core:dashboard")).status_code, 200)
        self.client.post(reverse("core:logout"))
        self.assertEqual(self.client.get(reverse("core:dashboard")).status_code, 302)

    def test_csrf_e_exigido(self):
        from django.test import Client

        cliente = Client(enforce_csrf_checks=True)
        cliente.force_login(self.usuario(self.atendente))
        self.assertEqual(cliente.post(reverse("pedidos:api_criar"), "{}", content_type="application/json").status_code, 403)

    def test_gerente_acessa_tudo(self):
        for rota in ("core:dashboard", "core:relatorios", "funcionarios:funcionario_lista", "estoque:fornecedor_lista"):
            self.assertEqual(self.status(self.gerente, rota), 200, rota)

    def test_atendente(self):
        self.assertEqual(self.status(self.atendente, "pedidos:novo"), 200)
        self.assertEqual(self.status(self.atendente, "clientes:cliente_novo"), 200)
        self.assertEqual(self.status(self.atendente, "core:dashboard"), 403)
        self.assertEqual(self.status(self.atendente, "funcionarios:funcionario_lista"), 403)
        self.assertEqual(self.status(self.atendente, "cardapio:produto_novo"), 403)

    def test_cozinheiro(self):
        self.assertEqual(self.status(self.cozinheiro, "pedidos:acompanhamento"), 200)
        self.assertEqual(self.status(self.cozinheiro, "estoque:ingrediente_lista"), 200)
        self.assertEqual(self.status(self.cozinheiro, "pedidos:novo"), 403)
        self.assertEqual(self.status(self.cozinheiro, "clientes:cliente_lista"), 403)

    def test_entregador_ve_apenas_suas_entregas(self):
        pedido = criar_pedido(self.dados_delivery())
        self.assertEqual(self.status(self.func_entregador, "pedidos:pedido_detalhe", pedido.pk), 404)
        Entrega.objects.filter(pedido=pedido).update(entregador=self.entregador, status="atribuida")
        self.assertEqual(self.status(self.func_entregador, "pedidos:pedido_detalhe", pedido.pk), 200)
        self.assertEqual(self.status(self.func_entregador, "pedidos:novo"), 403)

    def test_entregador_registra_pagamento_somente_da_sua_entrega(self):
        pedido = criar_pedido(self.dados_delivery())
        self.client.force_login(self.usuario(self.func_entregador))
        rota = reverse("pagamentos:registrar", args=[pedido.pk])
        dados = {"forma": "dinheiro", "valor": "27.00"}
        self.assertEqual(self.client.post(rota, dados).status_code, 404)
        Entrega.objects.filter(pedido=pedido).update(entregador=self.entregador, status="atribuida")
        self.assertEqual(self.client.post(rota, dados).status_code, 302)
        self.assertEqual(pedido.pagamentos.count(), 1)

    def test_perfil_acompanha_cargo_vigente(self):
        from django.utils import timezone

        from apps.funcionarios.services import sincronizar_perfis

        self.atendente.historico_cargos.update(data_fim=timezone.localdate() - timezone.timedelta(days=1))
        sincronizar_perfis(self.atendente)
        self.assertFalse(self.usuario(self.atendente).groups.exists())


class TelasTests(CenarioTestCase):
    def test_todas_as_listagens_abrem(self):
        criar_pedido(self.dados_delivery(pagamentos=[{"forma": "pix", "valor": "27"}]))
        self.client.force_login(self.usuario(self.gerente))
        rotas = [
            "core:dashboard", "core:api_graficos", "core:relatorios", "pedidos:novo", "pedidos:acompanhamento",
            "pedidos:api_quadro", "pedidos:pedido_lista", "pedidos:mesa_lista", "pedidos:avaliacao_lista",
            "pagamentos:pagamento_lista", "entregas:entrega_lista", "entregas:entregador_lista", "entregas:faixa_lista",
            "clientes:cliente_lista", "cardapio:produto_lista", "cardapio:categoria_lista", "cardapio:combo_lista",
            "cardapio:variacao_lista", "cardapio:tipovariacao_lista", "cardapio:adicional_lista",
            "estoque:ingrediente_lista", "estoque:movimentacao_lista", "estoque:fornecedor_lista",
            "promocoes:promocao_lista", "promocoes:cupom_lista", "funcionarios:funcionario_lista", "funcionarios:cargo_lista",
            "clientes:cliente_novo", "cardapio:produto_novo", "cardapio:combo_novo", "estoque:ingrediente_novo",
            "funcionarios:funcionario_novo", "promocoes:promocao_novo", "promocoes:cupom_novo", "entregas:entregador_novo",
        ]
        for rota in rotas:
            self.assertEqual(self.client.get(reverse(rota)).status_code, 200, rota)

    def test_dados_iniciais_das_migrations(self):
        nomes = set(Categoria.objects.values_list("nome", flat=True))
        self.assertTrue({"Lanches", "Bebidas", "Porções", "Sobremesas"} <= nomes)


class FuncionarioTests(CenarioTestCase):
    def test_cadastra_funcionario_com_dois_cargos_e_acesso(self):
        from apps.funcionarios.models import Cargo

        self.client.force_login(self.usuario(self.gerente))
        hoje = "2026-01-10"
        self.client.post(reverse("funcionarios:funcionario_novo"), {
            "nome": "Pessoa Nova", "cpf": "987.654.321-00", "telefone": "(47) 98888-1111", "data_admissao": hoje,
            "ativo": "on", "username": "pessoa.nova", "senha": "Sabor@Forte2026", **formset("cargos", 2),
            "cargos-0-cargo": Cargo.objects.get(nome="Atendente").pk, "cargos-0-data_inicio": hoje,
            "cargos-1-cargo": Cargo.objects.get(nome="Cozinheiro").pk, "cargos-1-data_inicio": hoje,
        })
        funcionario = Funcionario.objects.get(nome="Pessoa Nova")
        self.assertEqual(funcionario.cargos_vigentes().count(), 2)
        self.assertEqual(set(funcionario.usuario.groups.values_list("name", flat=True)), {"Atendente", "Cozinheiro"})


class DemoTests(TestCase):
    def test_carga_nao_duplica(self):
        os.environ.setdefault("DEMO_PASSWORD", SENHA)
        call_command("carregar_demo", stdout=StringIO())
        pedidos = Pedido.objects.count()
        clientes = Cliente.objects.count()
        self.assertGreater(pedidos, 50)
        call_command("carregar_demo", stdout=StringIO())
        self.assertEqual(Pedido.objects.count(), pedidos)
        self.assertEqual(Cliente.objects.count(), clientes)
        self.assertTrue(Endereco.objects.exists())


class BancoTests(TestCase):
    def test_conexao_usa_postgresql(self):
        self.assertEqual(connection.vendor, "postgresql")
        with connection.cursor() as cursor:
            cursor.execute("SELECT version()")
            self.assertIn("PostgreSQL", cursor.fetchone()[0])

    def test_saude_responde_sem_login(self):
        resposta = self.client.get(reverse("core:saude"))
        self.assertEqual(resposta.json(), {"status": "ok", "banco": "postgresql"})

    @skipUnless(os.environ.get("RUNNING_IN_DOCKER") == "true", "Executado somente dentro do Docker Compose.")
    def test_backend_acessa_banco_pelo_nome_do_servico(self):
        self.assertEqual(connection.settings_dict["HOST"], "db")
        with connection.cursor() as cursor:
            cursor.execute("SELECT inet_server_addr() IS NOT NULL")
            self.assertTrue(cursor.fetchone()[0])
