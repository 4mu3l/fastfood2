import json
from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, connection, transaction
from django.urls import reverse
from django.utils import timezone

from apps.core.testes_base import CenarioTestCase
from apps.entregas.models import StatusEntrega
from apps.entregas.services import definir_entregador
from apps.estoque.models import MovimentacaoEstoque
from apps.estoque.services import consumo_estimado
from apps.pagamentos.models import Pagamento
from apps.pagamentos.services import estornar_pagamento, registrar_pagamentos
from apps.pedidos.models import HistoricoStatus, ItemPedido, Pedido, StatusPedido as S
from apps.pedidos.services import alterar_status, avaliar_pedido, calcular_resumo, criar_pedido
from apps.promocoes.models import Promocao, PromocaoProduto, UtilizacaoCupom


class CriacaoPedidoTests(CenarioTestCase):
    def test_cria_pedido_com_historico_inicial(self):
        pedido = criar_pedido(self.dados_pedido())
        self.assertEqual(pedido.status, S.RECEBIDO)
        self.assertEqual(pedido.itens.count(), 1)
        self.assertEqual(pedido.historico.get().status_novo, S.RECEBIDO)

    def test_pedido_exige_item(self):
        with self.assertRaisesMessage(ValidationError, "pelo menos um item"):
            criar_pedido(self.dados_pedido(itens=[]))

    def test_consumo_local_exige_mesa(self):
        with self.assertRaisesMessage(ValidationError, "exige uma mesa"):
            criar_pedido(self.dados_pedido(modalidade="local"))
        pedido = criar_pedido(self.dados_pedido(modalidade="local", mesa=self.mesa.pk))
        self.assertEqual(pedido.mesa, self.mesa)

    def test_balcao_aceita_pedido_sem_cliente(self):
        self.assertIsNone(criar_pedido(self.dados_pedido()).cliente)

    def test_aplicativo_exige_cliente(self):
        with self.assertRaisesMessage(ValidationError, "exigem cliente"):
            criar_pedido(self.dados_pedido(tipo_atendimento="aplicativo"))

    def test_delivery_exige_cliente_e_endereco(self):
        with self.assertRaisesMessage(ValidationError, "exigem cliente"):
            criar_pedido(self.dados_pedido(modalidade="delivery"))
        with self.assertRaisesMessage(ValidationError, "exige um endereço"):
            criar_pedido(self.dados_pedido(modalidade="delivery", cliente=self.cliente.pk, entrega={"taxa": "5"}))

    def test_produto_indisponivel_e_rejeitado(self):
        self.burger.disponivel = False
        self.burger.save()
        with self.assertRaisesMessage(ValidationError, "indisponível"):
            criar_pedido(self.dados_pedido())

    def test_combo_com_produto_indisponivel_e_rejeitado(self):
        self.refrigerante.disponivel = False
        self.refrigerante.save()
        with self.assertRaisesMessage(ValidationError, "indisponível"):
            criar_pedido(self.dados_pedido(itens=[{"combo": self.combo.pk, "quantidade": 1}]))

    def test_atendente_precisa_ter_o_cargo(self):
        with self.assertRaisesMessage(ValidationError, "não exerce a função"):
            criar_pedido(self.dados_pedido(atendente=self.cozinheiro.pk))

    def test_variacao_obrigatoria(self):
        dados = self.dados_pedido(itens=[{"produto": self.burger.pk, "quantidade": 1}])
        with self.assertRaisesMessage(ValidationError, "Escolha Tamanho"):
            criar_pedido(dados)

    def test_estoque_insuficiente_bloqueia_sem_gravar(self):
        self.pao.quantidade_estoque = 0
        self.pao.save()
        with self.assertRaisesMessage(ValidationError, "Estoque insuficiente de Pão"):
            criar_pedido(self.dados_pedido())
        self.assertFalse(Pedido.objects.exists())

    def test_falha_nos_pagamentos_desfaz_o_pedido_inteiro(self):
        dados = self.dados_pedido(pagamentos=[{"forma": "pix", "valor": "999"}])
        with self.assertRaises(ValidationError), transaction.atomic():
            criar_pedido(dados)
        self.assertFalse(Pedido.objects.exists())
        self.assertFalse(ItemPedido.objects.exists())

    def test_banco_rejeita_item_com_produto_e_combo(self):
        pedido = criar_pedido(self.dados_pedido())
        with self.assertRaises(IntegrityError), transaction.atomic():
            ItemPedido.objects.create(
                pedido=pedido, produto=self.burger, combo=self.combo, quantidade=1, preco_base=1
            )

    def test_banco_rejeita_consumo_local_sem_mesa(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Pedido.objects.create(tipo_atendimento="balcao", modalidade="local", atendente=self.atendente)


class CalculoTests(CenarioTestCase):
    def test_total_considera_variacao_adicional_e_quantidade(self):
        pedido = criar_pedido(self.dados_pedido(itens=[{
            "produto": self.burger.pk, "quantidade": 2, "variacoes": [self.duplo.pk],
            "adicionais": [{"id": self.adicional_bacon.pk, "quantidade": 2}],
        }]))
        self.assertEqual(pedido.valor_total, Decimal("76.00"))  # (20 + 8 + 2×5) × 2
        self.assertEqual(pedido.itens.get().preco_unitario, Decimal("38.00"))

    def test_combo_usa_preco_promocional(self):
        pedido = criar_pedido(self.dados_pedido(itens=[{"combo": self.combo.pk, "quantidade": 2}]))
        self.assertEqual(pedido.valor_total, Decimal("46.00"))

    def test_taxa_por_faixa_de_distancia_entra_no_total(self):
        pedido = criar_pedido(self.dados_delivery())
        self.assertEqual(pedido.entrega.taxa, Decimal("7.00"))
        self.assertEqual(pedido.valor_total, Decimal("27.00"))

    def test_preco_do_navegador_e_ignorado(self):
        dados = self.dados_pedido()
        dados["itens"][0]["preco"] = "0.01"
        dados["valor_total"] = "0.01"
        self.assertEqual(criar_pedido(dados).valor_total, Decimal("20.00"))

    def test_mudanca_de_preco_nao_altera_pedido_antigo(self):
        pedido = criar_pedido(self.dados_pedido())
        self.burger.preco_base = Decimal("99.00")
        self.burger.save()
        self.simples.ajuste_preco = Decimal("50.00")
        self.simples.save()
        self.assertEqual(Pedido.objects.get(pk=pedido.pk).subtotal, Decimal("20.00"))

    def test_promocao_vigente_altera_preco_e_fica_registrada(self):
        agora = timezone.now()
        promocao = Promocao.objects.create(nome="Promo", data_inicio=agora - timedelta(hours=1), data_fim=agora + timedelta(hours=1))
        PromocaoProduto.objects.create(promocao=promocao, produto=self.burger, percentual_desconto=25)
        pedido = criar_pedido(self.dados_pedido())
        self.assertEqual(pedido.valor_total, Decimal("15.00"))
        self.assertEqual(pedido.itens.get().promocao, promocao)

    def test_promocao_encerrada_nao_altera_preco(self):
        agora = timezone.now()
        promocao = Promocao.objects.create(nome="Antiga", data_inicio=agora - timedelta(days=9), data_fim=agora - timedelta(days=8))
        PromocaoProduto.objects.create(promocao=promocao, produto=self.burger, preco_promocional=Decimal("1.00"))
        self.assertEqual(calcular_resumo(self.dados_pedido()).total, Decimal("20.00"))
        self.assertTrue(Promocao.objects.filter(pk=promocao.pk).exists())


class CupomTests(CenarioTestCase):
    def dados(self):
        return self.dados_pedido(cliente=self.cliente.pk, cupom="dez")

    def test_aplica_desconto_percentual(self):
        pedido = criar_pedido(self.dados())
        self.assertEqual(pedido.valor_total, Decimal("18.00"))
        self.assertEqual(pedido.utilizacao_cupom.valor_desconto, Decimal("2.00"))

    def test_cliente_nao_repete_cupom(self):
        criar_pedido(self.dados())
        with self.assertRaisesMessage(ValidationError, "já utilizou"):
            criar_pedido(self.dados())

    def test_banco_impede_uso_duplicado(self):
        primeiro = criar_pedido(self.dados())
        segundo = criar_pedido(self.dados_pedido(cliente=self.cliente.pk))
        with self.assertRaises(IntegrityError), transaction.atomic():
            UtilizacaoCupom.objects.create(pedido=segundo, cupom=self.cupom, cliente=self.cliente, valor_desconto=1)
        self.assertEqual(primeiro.utilizacao_cupom.cupom, self.cupom)

    def test_cupom_exige_cliente(self):
        with self.assertRaisesMessage(ValidationError, "Identifique o cliente"):
            criar_pedido(self.dados_pedido(cupom="DEZ"))

    def test_cupom_vencido_e_rejeitado(self):
        self.cupom.data_fim = timezone.now() - timedelta(minutes=1)
        self.cupom.data_inicio = timezone.now() - timedelta(days=2)
        self.cupom.save()
        with self.assertRaisesMessage(ValidationError, "fora da validade"):
            criar_pedido(self.dados())

    def test_cancelamento_libera_cupom(self):
        pedido = criar_pedido(self.dados())
        alterar_status(pedido, S.CANCELADO)
        self.assertEqual(criar_pedido(self.dados()).valor_total, Decimal("18.00"))


class PagamentoTests(CenarioTestCase):
    def test_multiplas_formas_sao_registradas_individualmente(self):
        pedido = criar_pedido(self.dados_pedido(pagamentos=[
            {"forma": "dinheiro", "valor": "8"}, {"forma": "pix", "valor": "12"},
        ]))
        self.assertEqual(pedido.pagamentos.count(), 2)
        self.assertEqual(pedido.total_pago, Decimal("20.00"))
        self.assertEqual(pedido.situacao_pagamento, "Pago")

    def test_pagamento_nao_ultrapassa_total(self):
        pedido = criar_pedido(self.dados_pedido())
        with self.assertRaisesMessage(ValidationError, "saldo do pedido"):
            registrar_pagamentos(pedido, [{"forma": "pix", "valor": "20.01"}])

    def test_forma_invalida_e_rejeitada(self):
        pedido = criar_pedido(self.dados_pedido())
        with self.assertRaisesMessage(ValidationError, "forma de pagamento"):
            registrar_pagamentos(pedido, [{"forma": "cheque", "valor": "5"}])

    def test_conclusao_exige_pagamento_integral(self):
        pedido = criar_pedido(self.dados_pedido(pagamentos=[{"forma": "pix", "valor": "5"}]))
        alterar_status(pedido, S.EM_PREPARO)
        alterar_status(pedido, S.PRONTO)
        with self.assertRaisesMessage(ValidationError, "precisam corresponder"):
            alterar_status(pedido, S.CONCLUIDO)
        registrar_pagamentos(pedido, [{"forma": "debito", "valor": "15"}])
        self.assertEqual(alterar_status(pedido, S.CONCLUIDO).status, S.CONCLUIDO)

    def test_estorno_devolve_saldo(self):
        pedido = criar_pedido(self.dados_pedido(pagamentos=[{"forma": "pix", "valor": "20"}]))
        estornar_pagamento(pedido.pagamentos.get())
        self.assertEqual(Pedido.objects.get(pk=pedido.pk).saldo_a_pagar, Decimal("20.00"))

    def test_cancelamento_estorna_pagamentos(self):
        pedido = criar_pedido(self.dados_pedido(pagamentos=[{"forma": "pix", "valor": "20"}]))
        alterar_status(pedido, S.CANCELADO)
        self.assertIsNotNone(Pagamento.objects.get(pedido=pedido).estornado_em)


class StatusTests(CenarioTestCase):
    def test_cada_mudanca_gera_novo_historico(self):
        pedido = criar_pedido(self.dados_pedido())
        alterar_status(pedido, S.EM_PREPARO, observacao="Cozinha iniciou")
        alterar_status(pedido, S.PRONTO)
        historico = list(pedido.historico.values_list("status_anterior", "status_novo"))
        self.assertEqual(historico, [(None, S.RECEBIDO), (S.RECEBIDO, S.EM_PREPARO), (S.EM_PREPARO, S.PRONTO)])
        self.assertTrue(all(h.data_hora for h in pedido.historico.all()))

    def test_transicao_invalida_e_rejeitada(self):
        pedido = criar_pedido(self.dados_pedido())
        with self.assertRaisesMessage(ValidationError, "Não é possível passar"):
            alterar_status(pedido, S.CONCLUIDO)
        self.assertEqual(pedido.historico.count(), 1)

    def test_historico_e_imutavel_no_banco(self):
        pedido = criar_pedido(self.dados_pedido())
        registro = pedido.historico.get()
        with self.assertRaises(IntegrityError), transaction.atomic():
            HistoricoStatus.objects.filter(pk=registro.pk).update(observacao="alterado")
        with self.assertRaises(IntegrityError), transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute("DELETE FROM historico_status WHERE id = %s", [registro.pk])

    def test_saida_exige_entregador_responsavel(self):
        pedido = criar_pedido(self.dados_delivery())
        alterar_status(pedido, S.EM_PREPARO)
        alterar_status(pedido, S.PRONTO)
        with self.assertRaisesMessage(ValidationError, "entregador responsável"):
            alterar_status(pedido, S.SAIU_ENTREGA)
        definir_entregador(pedido.entrega, self.entregador)
        pedido = alterar_status(pedido, S.SAIU_ENTREGA)
        self.assertEqual(pedido.entrega.status, StatusEntrega.EM_ROTA)

    def test_delivery_nao_conclui_sem_sair_para_entrega(self):
        pedido = criar_pedido(self.dados_delivery(pagamentos=[{"forma": "pix", "valor": "27"}]))
        alterar_status(pedido, S.EM_PREPARO)
        alterar_status(pedido, S.PRONTO)
        with self.assertRaisesMessage(ValidationError, "precisa sair para entrega"):
            alterar_status(pedido, S.CONCLUIDO)

    def test_perfis_limitam_as_transicoes(self):
        pedido = criar_pedido(self.dados_pedido())
        with self.assertRaises(PermissionDenied):
            alterar_status(pedido, S.EM_PREPARO, self.usuario(self.atendente))
        alterar_status(pedido, S.EM_PREPARO, self.usuario(self.cozinheiro))
        with self.assertRaises(PermissionDenied):
            alterar_status(pedido, S.CANCELADO, self.usuario(self.cozinheiro))

    def test_entregador_so_altera_a_propria_entrega(self):
        pedido = criar_pedido(self.dados_delivery())
        alterar_status(pedido, S.EM_PREPARO)
        alterar_status(pedido, S.PRONTO)
        with self.assertRaises(PermissionDenied):
            alterar_status(pedido, S.SAIU_ENTREGA, self.usuario(self.func_entregador))
        definir_entregador(pedido.entrega, self.entregador)
        alterar_status(pedido, S.SAIU_ENTREGA, self.usuario(self.func_entregador))

    def test_avaliacao_somente_apos_conclusao(self):
        pedido = criar_pedido(self.dados_pedido(pagamentos=[{"forma": "pix", "valor": "20"}]))
        with self.assertRaisesMessage(ValidationError, "concluídos"):
            avaliar_pedido(pedido, 5)
        alterar_status(pedido, S.EM_PREPARO)
        alterar_status(pedido, S.PRONTO)
        alterar_status(pedido, S.CONCLUIDO)
        self.assertEqual(avaliar_pedido(pedido, 5, "Ótimo").nota, 5)
        with self.assertRaisesMessage(ValidationError, "já foi avaliado"):
            avaliar_pedido(pedido, 4)


class EstoqueDoPedidoTests(CenarioTestCase):
    def saldo(self, ingrediente):
        ingrediente.refresh_from_db()
        return ingrediente.quantidade_estoque

    def test_baixa_inclui_composicao_e_adicionais(self):
        pedido = criar_pedido(self.dados_pedido(itens=[{
            "produto": self.burger.pk, "quantidade": 2, "variacoes": [self.simples.pk],
            "adicionais": [{"id": self.adicional_bacon.pk, "quantidade": 1}],
        }]))
        self.assertEqual(self.saldo(self.carne), 10000)
        alterar_status(pedido, S.EM_PREPARO)
        self.assertEqual(self.saldo(self.carne), 9700)
        self.assertEqual(self.saldo(self.pao), 98)
        self.assertEqual(self.saldo(self.bacon), 940)

    def test_baixa_de_combo_expande_os_produtos(self):
        pedido = criar_pedido(self.dados_pedido(itens=[{"combo": self.combo.pk, "quantidade": 3}]))
        alterar_status(pedido, S.EM_PREPARO)
        self.assertEqual(self.saldo(self.refri), 47)
        self.assertEqual(self.saldo(self.carne), 9550)

    def test_repetir_baixa_nao_duplica(self):
        from apps.estoque.services import baixar_estoque_do_pedido

        pedido = criar_pedido(self.dados_pedido())
        self.assertTrue(baixar_estoque_do_pedido(pedido))
        self.assertFalse(baixar_estoque_do_pedido(pedido))
        self.assertEqual(self.saldo(self.pao), 99)
        self.assertEqual(MovimentacaoEstoque.objects.filter(pedido=pedido, ingrediente=self.pao).count(), 1)

    def test_consumo_estimado_ignora_cancelados(self):
        criar_pedido(self.dados_pedido(itens=[{"combo": self.combo.pk, "quantidade": 2}]))
        alterar_status(criar_pedido(self.dados_pedido()), S.CANCELADO)
        hoje = timezone.localdate()
        consumo = {l["ingrediente"].nome: l["estimado"] for l in consumo_estimado(hoje, hoje)}
        self.assertEqual(consumo["Carne"], Decimal("300"))
        self.assertEqual(consumo["Refri"], Decimal("2"))


class ApiPedidoTests(CenarioTestCase):
    def setUp(self):
        self.client.force_login(self.usuario(self.atendente))

    def post(self, rota, dados):
        return self.client.post(rota, json.dumps(dados), content_type="application/json")

    def test_fluxo_completo_pela_api(self):
        calculo = self.post(reverse("pedidos:api_calcular"), self.dados_pedido())
        self.assertEqual(calculo.json()["total"], "20.00")
        resposta = self.post(reverse("pedidos:api_criar"), self.dados_pedido())
        self.assertEqual(resposta.status_code, 201)
        pedido = Pedido.objects.get(pk=resposta.json()["id"])
        self.assertEqual(self.client.get(resposta.json()["url"]).status_code, 200)
        self.assertEqual(pedido.valor_total, Decimal("20.00"))

    def test_api_devolve_erros_de_negocio(self):
        resposta = self.post(reverse("pedidos:api_criar"), self.dados_pedido(itens=[]))
        self.assertEqual(resposta.status_code, 400)
        self.assertIn("pelo menos um item", resposta.json()["erros"][0])

    def test_catalogo_oculta_indisponiveis(self):
        self.refrigerante.disponivel = False
        self.refrigerante.save()
        dados = self.client.get(reverse("pedidos:api_catalogo")).json()
        self.assertEqual([p["nome"] for p in dados["produtos"]], ["Burger"])
        self.assertEqual(dados["combos"], [])

    def test_status_por_perfil_sem_permissao_retorna_403(self):
        pedido = criar_pedido(self.dados_pedido())
        resposta = self.post(reverse("pedidos:api_status", args=[pedido.pk]), {"status": "em_preparo"})
        self.assertEqual(resposta.status_code, 403)
