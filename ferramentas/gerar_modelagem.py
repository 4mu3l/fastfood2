"""Gera MER, DER, dicionário de dados e modelo lógico a partir dos models e do
catálogo do PostgreSQL, garantindo coerência entre documentação e implementação.

Uso: python gerar_modelagem.py <pasta de saída> <caminho do mermaid.min.js>
"""
import html
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent / "sistema"
sys.path.insert(0, str(RAIZ))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

import django  # noqa: E402

django.setup()

from django.apps import apps  # noqa: E402
from django.db import connection, models  # noqa: E402
from openpyxl import Workbook  # noqa: E402
from openpyxl.styles import Alignment, Font, PatternFill  # noqa: E402
from openpyxl.utils import get_column_letter  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

SAIDA = Path(sys.argv[1])
MERMAID = Path(sys.argv[2])
SAIDA.mkdir(parents=True, exist_ok=True)

ENTIDADES = {
    "cliente": ("Forte", "Pessoa cadastrada que faz pedidos identificados."),
    "endereco": ("Fraca", "Endereço de um cliente; não existe sem ele."),
    "mesa": ("Forte", "Mesa do salão usada no consumo local."),
    "categoria": ("Forte", "Grupo do cardápio: lanches, bebidas, porções, sobremesas."),
    "produto": ("Forte", "Item vendável do cardápio, com preço-base."),
    "composicao_produto": ("Associativa", "Ingredientes de um produto e a quantidade de cada um (N:N)."),
    "tipo_variacao": ("Forte", "Grupo de opções, como tamanho e ponto da carne."),
    "variacao": ("Fraca", "Opção de um produto dentro de um tipo, com alteração de preço."),
    "adicional": ("Forte", "Extra opcional com preço próprio."),
    "produto_adicional": ("Associativa", "Adicionais aceitos por cada produto (N:N)."),
    "combo": ("Forte", "Conjunto de produtos vendido por preço promocional."),
    "item_combo": ("Associativa", "Produtos de um combo e suas quantidades (N:N)."),
    "fornecedor": ("Forte", "Empresa que abastece ingredientes."),
    "ingrediente": ("Forte", "Insumo mantido em estoque."),
    "movimentacao_estoque": ("Forte", "Lançamento imutável de entrada, saída ou ajuste de estoque."),
    "cargo": ("Forte", "Função exercida na lanchonete."),
    "funcionario": ("Forte", "Pessoa da equipe."),
    "historico_cargo": ("Associativa", "Período em que um funcionário exerceu um cargo (N:N com atributos)."),
    "entregador": ("Forte (especialização)", "Dados exclusivos do funcionário que faz entregas (1:1)."),
    "pedido": ("Forte", "Comanda registrada; o id é o código identificador."),
    "item_pedido": ("Fraca", "Linha do pedido: um produto ou um combo, em certa quantidade."),
    "item_pedido_variacao": ("Associativa", "Variações escolhidas em um item vendido (N:N)."),
    "item_pedido_adicional": ("Associativa", "Adicionais escolhidos em um item vendido (N:N)."),
    "historico_status": ("Fraca", "Registro imutável de cada mudança de status do pedido."),
    "avaliacao": ("Fraca", "Nota opcional de um pedido concluído (1:1)."),
    "pagamento": ("Fraca", "Parcela paga em uma forma de pagamento."),
    "entrega": ("Fraca", "Dados da entrega de um pedido de delivery (1:1)."),
    "faixa_taxa_entrega": ("Forte", "Tabela de taxa por distância máxima."),
    "cupom": ("Forte", "Código de desconto com período de validade."),
    "utilizacao_cupom": ("Associativa", "Uso de um cupom por um cliente em um pedido."),
    "promocao": ("Forte", "Campanha sazonal com início e término."),
    "promocao_produto": ("Associativa", "Produtos da promoção e condição de preço (N:N)."),
}

ID = "Identificador único gerado pelo banco."
DESCRICOES = {
    "cliente": {"id": ID, "nome": "Nome completo do cliente.", "telefone": "Telefone de contato; identifica o cliente no atendimento.", "email": "E-mail opcional, único quando informado.", "criado_em": "Data e hora do cadastro."},
    "endereco": {"id": ID, "cliente_id": "Cliente dono do endereço.", "apelido": "Identificação livre, como Casa ou Trabalho.", "logradouro": "Rua, avenida ou similar.", "numero": "Número do imóvel.", "complemento": "Apartamento, bloco ou referência.", "bairro": "Bairro.", "cidade": "Cidade.", "uf": "Sigla do estado com duas letras maiúsculas.", "cep": "Código postal.", "principal": "Indica o endereço sugerido nos pedidos.", "ativo": "Falso quando o endereço foi substituído ou removido, preservando entregas antigas."},
    "mesa": {"id": ID, "numero": "Número exibido na mesa.", "capacidade": "Quantidade de lugares.", "ativa": "Indica se pode receber novos pedidos."},
    "categoria": {"id": ID, "nome": "Nome da categoria.", "descricao": "Texto explicativo.", "ordem": "Posição de exibição no cardápio."},
    "produto": {"id": ID, "nome": "Nome de venda.", "descricao": "Descrição apresentada no cardápio.", "preco_base": "Preço antes de promoções, variações e adicionais.", "categoria_id": "Categoria do cardápio.", "imagem": "Caminho da imagem enviada.", "disponivel": "Falso impede a inclusão em novos pedidos.", "criado_em": "Data e hora do cadastro."},
    "composicao_produto": {"id": ID, "produto_id": "Produto preparado.", "ingrediente_id": "Ingrediente utilizado.", "quantidade": "Consumo por unidade do produto, na unidade do ingrediente."},
    "tipo_variacao": {"id": ID, "nome": "Nome do grupo de opções.", "obrigatorio": "Exige a escolha de uma opção quando o produto tiver variações do tipo."},
    "variacao": {"id": ID, "produto_id": "Produto ao qual a opção pertence.", "tipo_id": "Grupo da opção.", "nome": "Nome da opção, como Duplo.", "ajuste_preco": "Valor somado ao preço; pode ser negativo.", "ativa": "Indica se pode ser escolhida em novos pedidos."},
    "adicional": {"id": ID, "nome": "Nome do extra.", "preco": "Preço atual por unidade.", "ativo": "Indica se pode ser oferecido.", "ingrediente_id": "Ingrediente consumido pelo extra, quando houver.", "quantidade_ingrediente": "Quantidade consumida por unidade do extra."},
    "produto_adicional": {"id": ID, "produto_id": "Produto que aceita o adicional.", "adicional_id": "Adicional aceito."},
    "combo": {"id": ID, "nome": "Nome do combo.", "descricao": "Descrição apresentada no cardápio.", "preco_promocional": "Preço de venda do conjunto.", "imagem": "Caminho da imagem enviada.", "disponivel": "Falso impede a inclusão em novos pedidos."},
    "item_combo": {"id": ID, "combo_id": "Combo.", "produto_id": "Produto incluído.", "quantidade": "Unidades do produto no combo."},
    "fornecedor": {"id": ID, "nome": "Nome da empresa.", "cnpj": "CNPJ, único quando informado.", "telefone": "Telefone comercial.", "email": "E-mail comercial."},
    "ingrediente": {"id": ID, "nome": "Nome do insumo.", "unidade": "Unidade de medida do saldo e das composições.", "quantidade_estoque": "Saldo atual; alterado somente por movimentações.", "estoque_minimo": "Saldo que dispara o alerta de estoque baixo.", "fornecedor_id": "Fornecedor responsável pelo abastecimento."},
    "movimentacao_estoque": {"id": ID, "ingrediente_id": "Ingrediente movimentado.", "tipo": "Natureza do lançamento.", "quantidade": "Quantidade movimentada, sempre positiva.", "saldo_apos": "Saldo registrado logo após o lançamento.", "pedido_id": "Pedido que originou a baixa.", "usuario_id": "Usuário que registrou o lançamento.", "observacao": "Motivo ou detalhe.", "criado_em": "Data e hora do lançamento."},
    "cargo": {"id": ID, "nome": "Nome do cargo.", "descricao": "Atribuições.", "perfil": "Perfil de acesso concedido a quem exerce o cargo.", "percentual_comissao": "Percentual aplicado às vendas concluídas."},
    "funcionario": {"id": ID, "usuario_id": "Conta de acesso ao sistema, quando houver.", "nome": "Nome completo.", "cpf": "CPF, único por pessoa.", "telefone": "Telefone de contato.", "email": "E-mail de contato.", "data_admissao": "Data de admissão.", "ativo": "Falso bloqueia o acesso e novas atribuições."},
    "historico_cargo": {"id": ID, "funcionario_id": "Funcionário.", "cargo_id": "Cargo exercido.", "data_inicio": "Primeiro dia no cargo.", "data_fim": "Último dia; vazio indica período atual."},
    "entregador": {"id": ID, "funcionario_id": "Funcionário correspondente.", "veiculo": "Tipo de veículo.", "placa": "Placa, única quando houver.", "ativo": "Indica se pode receber entregas."},
    "pedido": {"id": "Código identificador do pedido.", "tipo_atendimento": "Canal de recebimento.", "modalidade": "Forma de consumo ou recebimento.", "cliente_id": "Cliente identificado, quando houver.", "mesa_id": "Mesa do consumo no local.", "atendente_id": "Atendente que recebeu o pedido; base da comissão.", "status": "Situação atual, igual ao último registro do histórico.", "observacoes": "Observações gerais.", "valor_total": "Total fechado: itens menos desconto mais taxa.", "criado_em": "Data e hora do registro."},
    "item_pedido": {"id": ID, "pedido_id": "Pedido.", "produto_id": "Produto vendido, se o item não for combo.", "combo_id": "Combo vendido, se o item não for produto.", "quantidade": "Quantidade vendida.", "preco_base": "Preço unitário praticado na venda, já com promoção.", "promocao_id": "Promoção aplicada, quando houver.", "observacao": "Instrução de preparo, como sem cebola."},
    "item_pedido_variacao": {"id": ID, "item_id": "Item do pedido.", "variacao_id": "Variação escolhida.", "ajuste_preco": "Alteração de preço praticada na venda."},
    "item_pedido_adicional": {"id": ID, "item_id": "Item do pedido.", "adicional_id": "Adicional escolhido.", "quantidade": "Quantidade por unidade do item.", "preco_unitario": "Preço praticado na venda."},
    "historico_status": {"id": ID, "pedido_id": "Pedido.", "status_anterior": "Status antes da mudança; vazio no registro inicial.", "status_novo": "Status aplicado.", "usuario_id": "Usuário responsável.", "observacao": "Motivo ou detalhe.", "data_hora": "Momento da mudança."},
    "avaliacao": {"id": ID, "pedido_id": "Pedido avaliado.", "nota": "Nota de 1 a 5.", "comentario": "Comentário do cliente.", "criado_em": "Data da avaliação."},
    "pagamento": {"id": ID, "pedido_id": "Pedido pago.", "forma": "Forma de pagamento.", "valor": "Valor pago nesta forma.", "registrado_por_id": "Usuário que registrou.", "criado_em": "Data e hora do registro.", "estornado_em": "Data e hora do estorno, quando houver."},
    "entrega": {"id": ID, "pedido_id": "Pedido de delivery.", "endereco_id": "Endereço de destino.", "entregador_id": "Entregador responsável; exigido antes da saída.", "distancia_km": "Distância até o endereço.", "taxa": "Taxa cobrada neste pedido.", "status": "Situação do trajeto."},
    "faixa_taxa_entrega": {"id": ID, "distancia_maxima_km": "Limite superior da faixa.", "valor": "Taxa da faixa."},
    "cupom": {"id": ID, "codigo": "Código digitado no pedido.", "tipo_desconto": "Valor fixo ou percentual.", "valor": "Valor em reais ou percentual.", "data_inicio": "Início da validade.", "data_fim": "Término da validade.", "ativo": "Permite desativar antes do término."},
    "utilizacao_cupom": {"id": ID, "pedido_id": "Pedido em que o cupom foi usado.", "cupom_id": "Cupom usado.", "cliente_id": "Cliente que usou; sustenta a unicidade cupom e cliente.", "valor_desconto": "Desconto concedido.", "utilizado_em": "Data e hora do uso.", "estornado_em": "Preenchido se o pedido foi cancelado, liberando novo uso."},
    "promocao": {"id": ID, "nome": "Nome da campanha.", "descricao": "Descrição.", "data_inicio": "Início.", "data_fim": "Término; promoções encerradas permanecem registradas."},
    "promocao_produto": {"id": ID, "promocao_id": "Promoção.", "produto_id": "Produto participante.", "preco_promocional": "Preço fixo durante a promoção.", "percentual_desconto": "Percentual sobre o preço-base."},
}

# coluna FK: (verbo, participação do lado referenciado, justificativa pela regra de negócio)
RELACOES = {
    "endereco.cliente_id": ("possui", "Parcial", "Endereço só é exigido quando há entrega (4.1)."),
    "pedido.cliente_id": ("faz", "Parcial", "Um cliente faz vários pedidos; balcão pode ser anônimo (4.1)."),
    "pedido.mesa_id": ("recebe", "Parcial", "Mesa recebe vários pedidos; cada pedido tem no máximo uma (4.1)."),
    "pedido.atendente_id": ("atende", "Parcial", "Todo pedido registra o atendente, base da comissão (4.5)."),
    "produto.categoria_id": ("agrupa", "Parcial", "Cardápio dividido em categorias (4.2)."),
    "composicao_produto.produto_id": ("é composto em", "Total", "Todo produto usa um ou mais ingredientes (4.6)."),
    "composicao_produto.ingrediente_id": ("compõe", "Parcial", "Um ingrediente serve a vários produtos (4.6)."),
    "variacao.produto_id": ("oferece", "Parcial", "Somente alguns produtos têm variações (4.2)."),
    "variacao.tipo_id": ("classifica", "Parcial", "Variações se agrupam por tipo, como tamanho (4.2)."),
    "adicional.ingrediente_id": ("consumido por", "Parcial", "O adicional pode consumir estoque (4.2 e 4.6)."),
    "produto_adicional.produto_id": ("aceita", "Parcial", "Produto pode aceitar vários adicionais (4.2)."),
    "produto_adicional.adicional_id": ("disponível em", "Parcial", "Um adicional serve a vários produtos (4.2)."),
    "item_combo.combo_id": ("reúne", "Total", "Combo reúne dois ou mais produtos (4.2)."),
    "item_combo.produto_id": ("integra", "Parcial", "Produto pode ser vendido só ou em combos (4.2)."),
    "ingrediente.fornecedor_id": ("abastece", "Parcial", "Um fornecedor abastece vários ingredientes (4.6)."),
    "movimentacao_estoque.ingrediente_id": ("movimenta", "Parcial", "Histórico de estoque por ingrediente (4.6)."),
    "movimentacao_estoque.pedido_id": ("baixa", "Parcial", "Saída ligada ao pedido que a causou (4.6)."),
    "movimentacao_estoque.usuario_id": ("registra", "Parcial", "Autoria da movimentação."),
    "funcionario.usuario_id": ("acessa como", "Parcial", "Conta de acesso opcional do funcionário."),
    "historico_cargo.funcionario_id": ("exerce", "Total", "Funcionário acumula cargos ao longo do tempo (4.5)."),
    "historico_cargo.cargo_id": ("é exercido em", "Parcial", "Um cargo tem vários ocupantes (4.5)."),
    "entregador.funcionario_id": ("especializa", "Parcial", "Somente parte da equipe faz entregas (4.4 e 4.5)."),
    "item_pedido.pedido_id": ("contém", "Total", "Pedido tem um ou mais itens (4.3)."),
    "item_pedido.produto_id": ("vendido em", "Parcial", "Item se refere a um produto ou combo (4.3)."),
    "item_pedido.combo_id": ("vendido em", "Parcial", "Item se refere a um produto ou combo (4.3)."),
    "item_pedido.promocao_id": ("aplicada em", "Parcial", "Registra a promoção praticada (4.7)."),
    "item_pedido_variacao.item_id": ("usa", "Parcial", "Variações escolhidas impactam preço e preparo (4.2)."),
    "item_pedido_variacao.variacao_id": ("escolhida em", "Parcial", "Uma variação aparece em várias vendas (4.2)."),
    "item_pedido_adicional.item_id": ("inclui", "Parcial", "Adicionais por item vendido (4.2)."),
    "item_pedido_adicional.adicional_id": ("escolhido em", "Parcial", "Um adicional aparece em várias vendas (4.2)."),
    "historico_status.pedido_id": ("registra", "Total", "Horário de cada mudança de status (4.3)."),
    "historico_status.usuario_id": ("altera", "Parcial", "Autoria da mudança."),
    "avaliacao.pedido_id": ("recebe", "Parcial", "Avaliação opcional ao final (4.3)."),
    "pagamento.pedido_id": ("é pago por", "Parcial", "Várias formas no mesmo pedido (4.3)."),
    "pagamento.registrado_por_id": ("registra", "Parcial", "Autoria do pagamento."),
    "entrega.pedido_id": ("gera", "Parcial", "Somente delivery tem entrega (4.4)."),
    "entrega.endereco_id": ("destina", "Parcial", "Entrega em endereço do cliente (4.4)."),
    "entrega.entregador_id": ("realiza", "Parcial", "Entregador faz várias entregas; cada uma tem um responsável (4.4)."),
    "utilizacao_cupom.pedido_id": ("utiliza", "Parcial", "Pedido pode usar um cupom (4.3)."),
    "utilizacao_cupom.cupom_id": ("é usado em", "Parcial", "Cupom é usado por vários clientes (4.3)."),
    "utilizacao_cupom.cliente_id": ("resgata", "Parcial", "Uso limitado a uma vez por cliente (4.3)."),
    "promocao_produto.promocao_id": ("abrange", "Total", "Promoção se aplica a um ou mais produtos (4.7)."),
    "promocao_produto.produto_id": ("participa de", "Parcial", "Produto participa de promoções ao longo do tempo (4.7)."),
}

DOMINIOS = {
    "clientes_e_pedidos": ("Clientes e pedidos", ["cliente", "endereco", "mesa", "pedido", "item_pedido", "item_pedido_variacao", "item_pedido_adicional", "historico_status", "avaliacao"]),
    "cardapio": ("Cardápio", ["categoria", "produto", "tipo_variacao", "variacao", "adicional", "produto_adicional", "combo", "item_combo"]),
    "estoque": ("Estoque", ["fornecedor", "ingrediente", "composicao_produto", "movimentacao_estoque"]),
    "equipe_e_entregas": ("Equipe e entregas", ["cargo", "funcionario", "historico_cargo", "entregador", "entrega", "faixa_taxa_entrega"]),
    "financeiro_e_promocoes": ("Pagamentos, cupons e promoções", ["pagamento", "cupom", "utilizacao_cupom", "promocao", "promocao_produto"]),
}

MODELOS = {m._meta.db_table: m for m in apps.get_models() if m._meta.db_table in ENTIDADES}
assert set(MODELOS) == set(ENTIDADES), set(MODELOS) ^ set(ENTIDADES)
ORDEM = [t for _, tabelas in DOMINIOS.values() for t in tabelas]
assert sorted(ORDEM) == sorted(ENTIDADES)


def consulta(sql, parametros=()):
    with connection.cursor() as cursor:
        cursor.execute(sql, parametros)
        return cursor.fetchall()


def restricoes(tabela):
    linhas = consulta(
        """SELECT conname, contype::text, pg_get_constraintdef(oid) FROM pg_constraint
           WHERE conrelid = %s::regclass ORDER BY contype, conname""", [tabela])
    tipos = {"p": "PRIMARY KEY", "f": "FOREIGN KEY", "u": "UNIQUE", "c": "CHECK"}
    saida = [(n, tipos.get(t, t), d) for n, t, d in linhas]
    for nome, definicao in consulta(
        """SELECT indexname, indexdef FROM pg_indexes WHERE tablename = %s AND indexdef LIKE 'CREATE UNIQUE%%'
           AND indexname NOT IN (SELECT conname FROM pg_constraint WHERE conrelid = %s::regclass)""", [tabela, tabela]):
        saida.append((nome, "UNIQUE parcial", definicao.split(" USING btree ")[-1]))
    return saida


def colunas(tabela):
    modelo = MODELOS[tabela]
    resultado = []
    for campo in modelo._meta.local_fields:
        coluna = campo.column
        assert coluna in DESCRICOES[tabela], (tabela, coluna)
        tipo = campo.db_type(connection)
        if isinstance(campo, models.ForeignKey):
            tipo = "bigint" if isinstance(campo.target_field, models.BigAutoField) else "integer"
        if isinstance(campo, models.BigAutoField):
            tipo = "bigint identity"
        chave = []
        if campo.primary_key:
            chave.append("PK")
        if campo.is_relation:
            chave.append(f"FK → {campo.related_model._meta.db_table}.{campo.target_field.column}")
        if campo.unique and not campo.primary_key:
            chave.append("Candidata")
        base, _, precisao = tipo.partition("(")
        dominio = ", ".join(f"{v}" for v, _ in campo.choices) if campo.choices else ""
        resultado.append({
            "coluna": coluna, "tipo": base, "tamanho": precisao.rstrip(")") or "—", "chave": "; ".join(chave) or "—",
            "obrigatorio": "Não" if campo.null else "Sim", "dominio": dominio or "—",
            "descricao": DESCRICOES[tabela][coluna], "campo": campo,
        })
    assert len(resultado) == len(DESCRICOES[tabela]), tabela
    return resultado


def fks():
    lista = []
    for tabela in ORDEM:
        for campo in MODELOS[tabela]._meta.local_fields:
            if campo.is_relation:
                chave = f"{tabela}.{campo.column}"
                assert chave in RELACOES, chave
                lista.append((tabela, campo, *RELACOES[chave]))
    assert len(lista) == len(RELACOES), set(RELACOES) - {f"{t}.{c.column}" for t, c, *_ in lista}
    return lista


FKS = fks()
N_N = [
    ("produto", "ingrediente", "composicao_produto", "quantidade"),
    ("produto", "adicional", "produto_adicional", "sem atributos próprios"),
    ("combo", "produto", "item_combo", "quantidade"),
    ("funcionario", "cargo", "historico_cargo", "data_inicio, data_fim"),
    ("promocao", "produto", "promocao_produto", "preco_promocional ou percentual_desconto"),
    ("item_pedido", "variacao", "item_pedido_variacao", "ajuste_preco"),
    ("item_pedido", "adicional", "item_pedido_adicional", "quantidade, preco_unitario"),
    ("cupom", "cliente", "utilizacao_cupom", "pedido_id, valor_desconto, datas"),
]


def gerar_dicionario():
    livro = Workbook()
    indice = livro.active
    indice.title = "Índice"
    cabecalho = PatternFill("solid", fgColor="202124")
    fonte = Font(bold=True, color="FFFFFF")
    quebra = Alignment(wrap_text=True, vertical="top")

    def linha_titulo(aba, numero, valores):
        for i, valor in enumerate(valores, 1):
            celula = aba.cell(numero, i, valor)
            celula.fill, celula.font, celula.alignment = cabecalho, fonte, quebra

    linha_titulo(indice, 1, ["Tabela", "Classificação", "Descrição", "Colunas"])
    for n, tabela in enumerate(ORDEM, 2):
        cols = colunas(tabela)
        indice.append([tabela, ENTIDADES[tabela][0], ENTIDADES[tabela][1], len(cols)])
        indice.cell(n, 1).hyperlink = f"#'{tabela[:31]}'!A1"
        aba = livro.create_sheet(tabela[:31])
        aba["A1"] = f"{tabela}: {ENTIDADES[tabela][1]}"
        aba["A1"].font = Font(bold=True, size=13)
        linha_titulo(aba, 3, ["Atributo", "Tipo", "Tamanho/precisão", "Chave", "Obrigatório", "Valores permitidos", "Descrição"])
        for c in cols:
            aba.append([c["coluna"], c["tipo"], c["tamanho"], c["chave"], c["obrigatorio"], c["dominio"], c["descricao"]])
        aba.append([])
        inicio = aba.max_row + 1
        linha_titulo(aba, inicio, ["Restrição", "Tipo", "Definição no PostgreSQL"])
        for r in restricoes(tabela):
            aba.append(list(r))
        for coluna, largura in zip("ABCDEFG", (28, 20, 16, 30, 12, 34, 62)):
            aba.column_dimensions[coluna].width = largura
        for fila in aba.iter_rows(min_row=4):
            for celula in fila:
                celula.alignment = quebra
        aba.freeze_panes = "A4"
    for coluna, largura in zip("ABCD", (26, 22, 70, 10)):
        indice.column_dimensions[coluna].width = largura
    indice.auto_filter.ref = f"A1:{get_column_letter(4)}{len(ORDEM) + 1}"
    livro.save(SAIDA / "03_dicionario_de_dados.xlsx")


def nome_tipo_mermaid(c):
    tipo = c["tipo"].replace(" ", "_")
    if c["tamanho"] != "—":
        tipo += "_" + c["tamanho"].replace(", ", "_")
    return tipo


NOTAS = {
    "pedido.valor_total": "derivado materializado", "pedido.status": "derivado do histórico",
    "ingrediente.quantidade_estoque": "derivado materializado", "movimentacao_estoque.saldo_apos": "registro histórico",
    "endereco.logradouro": "parte de atributo composto", "endereco.cep": "parte de atributo composto",
}


def mermaid_er(tabelas, com_atributos=True):
    linhas = ["erDiagram"]
    externos = set()
    for tabela, campo, verbo, participacao, _ in FKS:
        destino = campo.related_model._meta.db_table
        if tabela not in tabelas and destino not in tabelas:
            continue
        esquerda = "|o" if campo.null else "||"
        if campo.one_to_one:
            direita = "o|"
        else:
            direita = "|{" if participacao == "Total" else "o{"
        linhas.append(f'    {destino} {esquerda}--{direita} {tabela} : "{verbo}"')
        externos.update({tabela, destino} - set(tabelas))
    if com_atributos:
        for tabela in tabelas:
            linhas.append(f"    {tabela} {{")
            for c in colunas(tabela):
                chaves = []
                if "PK" in c["chave"]:
                    chaves.append("PK")
                if "FK" in c["chave"]:
                    chaves.append("FK")
                if "Candidata" in c["chave"]:
                    chaves.append("UK")
                nota = NOTAS.get(f"{tabela}.{c['coluna']}")
                texto = f"        {nome_tipo_mermaid(c)} {c['coluna']}"
                if chaves:
                    texto += " " + ", ".join(chaves)
                if nota:
                    texto += f' "{nota}"'
                linhas.append(texto)
            linhas.append("    }")
    if "auth_user" in externos and com_atributos:
        linhas += ["    auth_user {", "        integer id PK", "        varchar_150 username UK", "    }"]
    return "\n".join(linhas)


def renderizar_der(navegador):
    pagina = navegador.new_page(viewport={"width": 1600, "height": 1000}, device_scale_factor=1)
    pagina.set_content("<!doctype html><html><body style='margin:0;background:#fff'><div id='d'></div></body></html>")
    pagina.add_script_tag(path=str(MERMAID))
    pagina.evaluate("""mermaid.initialize({startOnLoad:false, maxTextSize:900000, maxEdges:2000, theme:'base',
      themeVariables:{primaryColor:'#FFF7E6', primaryBorderColor:'#B45309', primaryTextColor:'#1C1D20',
      lineColor:'#55585F', fontFamily:'Segoe UI, Arial, sans-serif', fontSize:'14px', tertiaryColor:'#FFFFFF'},
      er:{useMaxWidth:false, layoutDirection:'TB', entityPadding:10, minEntityWidth:150}})""")

    def desenhar(codigo):
        return pagina.evaluate("""async (codigo) => {
          const {svg} = await mermaid.render('g' + Date.now(), codigo);
          const d = document.getElementById('d'); d.innerHTML = svg;
          const s = d.querySelector('svg'); const v = s.viewBox.baseVal;
          s.setAttribute('width', v.width); s.setAttribute('height', v.height); s.style.maxWidth = 'none';
          return {w: Math.ceil(v.width), h: Math.ceil(v.height)};
        }""", codigo)

    medida = desenhar(mermaid_er(ORDEM))
    print("DER completo", medida)
    pagina.pdf(path=SAIDA / "02_DER_completo.pdf", width=f"{medida['w'] + 40}px", height=f"{medida['h'] + 40}px", print_background=True, page_ranges="1")
    fator = min(1, 9000 / max(medida["w"], medida["h"]))
    pagina.evaluate("f => { const s = document.querySelector('#d svg'); s.setAttribute('width', s.viewBox.baseVal.width * f); s.setAttribute('height', s.viewBox.baseVal.height * f); }", fator)
    pagina.set_viewport_size({"width": 1600, "height": 1000})
    pagina.locator("#d svg").screenshot(path=SAIDA / "02_DER_completo.png")
    for chave, (_, tabelas) in DOMINIOS.items():
        desenhar(mermaid_er(tabelas))
        pagina.locator("#d svg").screenshot(path=SAIDA / f"02_DER_{chave}.png")
    pagina.close()


E = html.escape


def tabela_html(titulos, linhas, classe=""):
    cab = "".join(f"<th>{E(t)}</th>" for t in titulos)
    corpo = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in l) + "</tr>" for l in linhas)
    return f"<table class='{classe}'><thead><tr>{cab}</tr></thead><tbody>{corpo}</tbody></table>"


def notacao_relacional(tabela):
    partes = []
    for c in colunas(tabela):
        nome = c["coluna"]
        if "PK" in c["chave"]:
            partes.append(f"<u>{nome}</u>")
        elif "FK" in c["chave"]:
            partes.append(f"<i>{nome}</i>")
        else:
            partes.append(nome)
    return f"<b>{tabela}</b>({', '.join(partes)})"


REGRAS = [
    ("4.1", "Cadastro obrigatório só para aplicativo ou delivery", "pedido.cliente_id opcional e CHECK pedido_cliente_em_delivery_ou_app."),
    ("4.1", "Histórico de pedidos por cliente", "FK pedido.cliente_id e tela de detalhe do cliente."),
    ("4.1", "Consumo no local tem uma mesa", "CHECK pedido_mesa_somente_consumo_local."),
    ("4.2", "Combo com dois ou mais produtos e preço próprio", "combo e item_combo; validação de quantidade mínima e de preço menor que a soma."),
    ("4.2", "Variações e adicionais com preço", "variacao, adicional e tabelas associativas por item, com o preço praticado."),
    ("4.2", "Observações por item", "item_pedido.observacao."),
    ("4.3", "Item é produto ou combo", "CHECK item_produto_ou_combo."),
    ("4.3", "Várias formas de pagamento", "pagamento (1:N) com validação do saldo; conclusão exige soma igual ao total."),
    ("4.3", "Horário de cada status", "historico_status com gatilho que impede UPDATE e DELETE."),
    ("4.3", "Cupom uma vez por cliente", "UNIQUE parcial cupom_uso_unico_por_cliente."),
    ("4.3", "Avaliação opcional", "avaliacao 1:1 com pedido, somente após a conclusão."),
    ("4.4", "Um entregador por pedido de delivery", "entrega 1:1 com pedido e FK para entregador; saída bloqueada sem responsável."),
    ("4.4", "Taxa varia com a distância", "faixa_taxa_entrega e entrega.taxa, valor praticado."),
    ("4.5", "Acúmulo e histórico de cargos", "historico_cargo com período."),
    ("4.5", "Atendente do pedido e comissão", "pedido.atendente_id, cargo.percentual_comissao e relatório mensal."),
    ("4.6", "Composição e consumo estimado", "composicao_produto e relatório de consumo."),
    ("4.6", "Sem baixa duplicada", "UNIQUE parcial movimentacao_baixa_unica_por_pedido."),
    ("4.7", "Promoções preservadas", "promocao e promocao_produto; encerradas não são excluídas; item_pedido.promocao_id."),
]

JUSTIFICATIVAS = [
    ("Endereço virou entidade, não atributo de Cliente", "Um cliente pode ter vários endereços e cada entrega precisa apontar para um deles. Como atributo, seria multivalorado, violando a 1FN. Endereços já usados são versionados: a edição cria um novo registro, e a entrega antiga mantém o destino real."),
    ("Funcionário e Cargo são N:N com período", "Uma FK de cargo em funcionário não representaria acúmulo de funções nem o passado. historico_cargo guarda início e término, atendendo à exigência de saber o cargo em cada período."),
    ("Status atual e histórico coexistem", "historico_status é a fonte de auditoria e pedido.status é uma cópia controlada para consulta rápida. Ambos mudam na mesma transação, e o gatilho do banco impede alterar o passado."),
    ("Preços são gravados no item vendido", "preco_base, ajuste_preco e preco_unitario não duplicam o cardápio: representam um fato diferente, o preço praticado naquela venda. Sem isso, reajustes alterariam pedidos antigos."),
    ("Item de pedido referencia produto ou combo", "Duas FKs opcionais com CHECK de exclusividade preservam integridade referencial real. Uma coluna genérica com tipo e id não permitiria FK; uma tabela de item por tipo duplicaria quantidade e observação."),
    ("Utilização de cupom é entidade própria", "A regra de um uso por cliente passa a ser garantida pelo banco. cliente_id é repetido de propósito, pois uma restrição UNIQUE não enxerga colunas de outra tabela. O cancelamento marca estorno e libera o cupom sem apagar o registro."),
    ("Baixa de estoque por livro-razão", "Cada alteração gera uma movimentação imutável. A UNIQUE parcial por pedido e ingrediente impede baixa duplicada mesmo diante de repetição da requisição. A baixa ocorre ao iniciar o preparo, quando o insumo é de fato usado."),
    ("Entregador é especialização 1:1", "Veículo e placa só valem para quem entrega. Colocá-los em funcionário geraria colunas nulas para o restante da equipe."),
]

REDUNDANCIAS = [
    ("pedido.valor_total", "Fechamento financeiro: congela o valor cobrado e é a referência dos pagamentos. Depende apenas de pedido.id; o cálculo usa outras tabelas, portanto não há dependência transitiva interna."),
    ("pedido.status", "Atalho de consulta, atualizado junto com historico_status na mesma transação."),
    ("ingrediente.quantidade_estoque", "Saldo corrente, alterado apenas pelo serviço que grava a movimentação, com bloqueio de linha."),
    ("movimentacao_estoque.saldo_apos", "Fato histórico do momento do lançamento."),
    ("utilizacao_cupom.cliente_id", "Viabiliza a restrição UNIQUE. pedido_id é chave candidata, logo a dependência parte de uma chave e a 3FN é mantida."),
]

CSS = """
@page { size: A4; margin: 18mm 15mm; }
body { font: 10.5pt/1.45 'Segoe UI', Arial, sans-serif; color: #1C1D20; }
h1 { font-size: 24pt; margin: 0 0 4pt; letter-spacing: -.02em; } h2 { font-size: 15pt; margin: 22pt 0 7pt; border-bottom: 2px solid #F59E0B; padding-bottom: 3pt; break-after: avoid; }
h3 { font-size: 11.5pt; margin: 12pt 0 3pt; break-after: avoid; } p { margin: 4pt 0 7pt; }
table { width: 100%; border-collapse: collapse; margin: 6pt 0 10pt; font-size: 8.8pt; } th { background: #202124; color: #fff; text-align: left; padding: 4pt 5pt; }
td { border-bottom: 1px solid #DDD; padding: 3.5pt 5pt; vertical-align: top; } tr { break-inside: avoid; } thead { display: table-header-group; }
.capa { padding: 20pt; background: #202124; color: #fff; border-radius: 8pt; margin-bottom: 14pt; } .capa p { color: #D5D6DA; margin: 0; }
.rel p { margin: 2.5pt 0; font-size: 9pt; overflow-wrap: anywhere; } i { color: #92400E; }
"""


def gerar_documento(navegador):
    entidades = [[f"<b>{t}</b>", E(ENTIDADES[t][0]), E(ENTIDADES[t][1])] for t in ORDEM]
    relacoes = []
    for tabela, campo, verbo, participacao, motivo in FKS:
        destino = campo.related_model._meta.db_table
        relacoes.append([
            f"{destino} <b>{E(verbo)}</b> {tabela}", "1:1" if campo.one_to_one else "1:N",
            f"{destino}: {participacao}<br>{tabela}: {'Parcial' if campo.null else 'Total'}", E(motivo),
        ])
    nn = [[f"{a} × {b}", f"<b>{c}</b>", E(d)] for a, b, c, d in N_N]
    logico = "".join(f"<p>{notacao_relacional(t)}</p>" for t in ORDEM)
    corpo = f"""
    <div class='capa'><h1>Sabor &amp; Cia</h1><p>Modelo Entidade-Relacionamento, modelo lógico e justificativas técnicas</p></div>
    <p>Este documento foi gerado a partir dos models Django e do catálogo do PostgreSQL. O DER, o dicionário de dados e o script DDL que acompanham a entrega têm a mesma origem. Os números entre parênteses remetem às seções de regras de negócio da Situação de Aprendizagem. A notação do DER é Pé-de-Galinha (Crow's Foot).</p>
    <h2>1. Da regra de negócio à estrutura</h2>{tabela_html(["Seção", "Regra", "Como o modelo atende"], [[a, E(b), E(c)] for a, b, c in REGRAS])}
    <h2>2. Entidades</h2><p>{len(ORDEM)} entidades, classificadas como fortes, fracas ou associativas.</p>{tabela_html(["Entidade", "Classificação", "Significado"], entidades)}
    <h2>3. Relacionamentos</h2><h3>Relacionamentos N:N, resolvidos por entidades associativas</h3>{tabela_html(["Relacionamento", "Associativa", "Atributos do vínculo"], nn)}
    <h3>Relacionamentos diretos, cardinalidade e participação</h3>{tabela_html(["Relacionamento", "Card.", "Participação", "Justificativa"], relacoes)}
    <h2>4. Tipos de atributos</h2>{tabela_html(["Tipo", "Onde ocorre", "Tratamento"], [
        ["Chave", "id em todas as entidades. Candidatas: cliente.telefone, funcionario.cpf, cupom.codigo, produto.nome, entre outras", "PRIMARY KEY e UNIQUE"],
        ["Composto", "Endereço: logradouro, número, complemento, bairro, cidade, UF, CEP", "Decomposto em colunas atômicas"],
        ["Multivalorado", "Endereços do cliente, cargos do funcionário, formas de pagamento do pedido", "Transformado em entidades próprias"],
        ["Derivado, não armazenado", "Subtotal do item e do pedido, total pago, saldo a pagar, situação do pagamento, situação de cupom e promoção, estoque baixo", "Calculado em consultas e propriedades"],
        ["Derivado, armazenado", "pedido.valor_total, pedido.status, ingrediente.quantidade_estoque", "Redundância controlada, explicada na seção 6"],
    ])}
    <h2>5. Modelo lógico</h2><p>Notação: <u>chave primária</u>, <i>chave estrangeira</i>. O DDL completo, com tipos e restrições, está em 04_modelo_logico_DDL.sql.</p><div class='rel'>{logico}</div>
    <h2>6. Verificação de normalização</h2>
    <h3>1ª Forma Normal</h3><p>Todos os atributos são atômicos. Grupos repetitivos, como endereços, cargos, itens e pagamentos, foram movidos para tabelas próprias.</p>
    <h3>2ª Forma Normal</h3><p>Todas as tabelas têm chave primária simples, logo não há dependência parcial dela. Nas associativas, as chaves candidatas compostas (por exemplo, produto e ingrediente) determinam integralmente os atributos do vínculo: a quantidade depende do par, e não de um só lado.</p>
    <h3>3ª Forma Normal</h3><p>Dados de outra entidade são obtidos por FK: o nome da categoria não fica em produto, e o fornecedor não fica repetido em ingrediente. Em endereço, CEP não foi tratado como determinante porque CEPs gerais atendem cidades inteiras, e nomes de bairro e cidade se repetem em locais diferentes.</p>
    <h3>Redundâncias controladas</h3>{tabela_html(["Coluna", "Motivo e efeito na 3FN"], [[f"<b>{a}</b>", E(b)] for a, b in REDUNDANCIAS])}
    <h2>7. Justificativas técnicas</h2>{"".join(f"<h3>{i}. {E(t)}</h3><p>{E(d)}</p>" for i, (t, d) in enumerate(JUSTIFICATIVAS, 1))}
    """
    pagina = navegador.new_page()
    pagina.set_content(f"<!doctype html><html lang='pt-BR'><head><meta charset='utf-8'><style>{CSS}</style></head><body>{corpo}</body></html>")
    pagina.pdf(path=SAIDA / "01_MER_e_justificativas.pdf", format="A4", print_background=True, display_header_footer=True,
               header_template="<span></span>", margin={"top": "18mm", "bottom": "18mm", "left": "15mm", "right": "15mm"},
               footer_template="<div style='font-size:8px;width:100%;text-align:center;color:#777'><span class='pageNumber'></span> / <span class='totalPages'></span></div>")
    pagina.close()


gerar_dicionario()
with sync_playwright() as p:
    navegador = p.chromium.launch(channel="msedge", headless=True)
    gerar_documento(navegador)
    renderizar_der(navegador)
    navegador.close()
print("Tabelas:", len(ORDEM), "| FKs:", len(FKS), "| Colunas:", sum(len(DESCRICOES[t]) for t in ORDEM))
