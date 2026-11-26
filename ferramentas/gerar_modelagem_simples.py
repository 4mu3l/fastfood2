"""Gera MER, DER, dicionário de dados e modelo lógico a partir dos models e do
PostgreSQL, para manter a documentação igual ao sistema.

Uso (dentro de "python manage.py shell"):
    sys.argv = ["", "pasta_de_saida", "caminho/mermaid.min.js"]; runpy.run_path(este_arquivo)
"""
import html
import sys
from pathlib import Path

from django.apps import apps
from django.db import connection, models
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from playwright.sync_api import sync_playwright

SAIDA = Path(sys.argv[1])
MERMAID = Path(sys.argv[2])
SAIDA.mkdir(parents=True, exist_ok=True)
E = html.escape

# tabela: (tipo de entidade, significado, domínio)
ENTIDADES = {
    "cliente": ("Forte", "Pessoa que faz pedidos identificados.", "clientes"),
    "endereco": ("Fraca", "Endereço de um cliente; não existe sem ele.", "clientes"),
    "mesa": ("Forte", "Mesa do salão para consumo no local.", "clientes"),
    "categoria": ("Forte", "Grupo do cardápio (Lanches, Bebidas, Porções, Sobremesas).", "cardapio"),
    "produto": ("Forte", "Item vendido no cardápio.", "cardapio"),
    "tipo_variacao": ("Forte", "Grupo de opções, como Tamanho ou Ponto da carne.", "cardapio"),
    "variacao": ("Fraca", "Opção de um produto que muda o preço.", "cardapio"),
    "adicional": ("Forte", "Extra opcional com preço próprio.", "cardapio"),
    "produto_adicional": ("Associativa", "Adicionais que cada produto aceita (N:N).", "cardapio"),
    "combo": ("Forte", "Dois ou mais produtos vendidos juntos por um preço promocional.", "cardapio"),
    "item_combo": ("Associativa", "Produtos de cada combo e a quantidade (N:N).", "cardapio"),
    "fornecedor": ("Forte", "Empresa que fornece ingredientes.", "estoque"),
    "ingrediente": ("Forte", "Insumo guardado no estoque.", "estoque"),
    "composicao_produto": ("Associativa", "Receita: ingredientes de cada produto e a quantidade (N:N).", "estoque"),
    "movimentacao_estoque": ("Forte", "Entrada ou saída de um ingrediente no estoque.", "estoque"),
    "cargo": ("Forte", "Função: Gerente, Atendente, Cozinheiro ou Entregador.", "equipe"),
    "funcionario": ("Forte", "Pessoa da equipe.", "equipe"),
    "historico_cargo": ("Associativa", "Cargos de cada funcionário e o período em que exerceu (N:N).", "equipe"),
    "entregador": ("Especialização", "Dados do funcionário que faz entregas (1:1 com funcionário).", "equipe"),
    "faixa_taxa_entrega": ("Forte", "Taxa de entrega cobrada até certa distância.", "equipe"),
    "entrega": ("Fraca", "Entrega de um pedido de delivery (1:1 com pedido).", "equipe"),
    "pedido": ("Forte", "Pedido feito no balcão, por telefone ou aplicativo.", "pedidos"),
    "item_pedido": ("Fraca", "Produto ou combo dentro de um pedido.", "pedidos"),
    "item_pedido_variacao": ("Associativa", "Variações escolhidas em cada item (N:N).", "pedidos"),
    "item_pedido_adicional": ("Associativa", "Adicionais escolhidos em cada item (N:N).", "pedidos"),
    "pagamento": ("Fraca", "Parte do valor paga em uma forma de pagamento.", "pedidos"),
    "historico_status": ("Fraca", "Registro de cada mudança de status do pedido.", "pedidos"),
    "avaliacao": ("Fraca", "Avaliação opcional de um pedido entregue (1:1).", "pedidos"),
    "promocao": ("Forte", "Campanha de preço com data de início e fim.", "promocoes"),
    "promocao_produto": ("Associativa", "Produtos da promoção e o preço promocional (N:N).", "promocoes"),
    "cupom": ("Forte", "Código de desconto com validade.", "promocoes"),
    "utilizacao_cupom": ("Associativa", "Uso de um cupom por um cliente em um pedido.", "promocoes"),
}

DOMINIOS = {
    "clientes": "Clientes e salão", "cardapio": "Cardápio", "estoque": "Estoque",
    "equipe": "Equipe e entregas", "pedidos": "Pedidos", "promocoes": "Promoções e cupons",
}

ID = "Identificador único, gerado automaticamente."
DESCRICOES = {
    "cliente": {"id": ID, "nome": "Nome do cliente.", "telefone": "Telefone; não pode repetir.", "email": "E-mail (opcional)."},
    "endereco": {"id": ID, "cliente_id": "Cliente dono do endereço.", "rua": "Rua.", "numero": "Número.", "complemento": "Complemento (opcional).", "bairro": "Bairro.", "cidade": "Cidade.", "principal": "Indica o endereço principal."},
    "mesa": {"id": ID, "numero": "Número da mesa; não pode repetir.", "lugares": "Quantidade de lugares."},
    "categoria": {"id": ID, "nome": "Nome da categoria."},
    "produto": {"id": ID, "nome": "Nome do produto.", "categoria_id": "Categoria do produto.", "descricao": "Descrição.", "preco": "Preço de venda; deve ser maior que zero.", "imagem": "Foto do produto (caminho do arquivo).", "disponivel": "Se falso, não aparece em novos pedidos."},
    "tipo_variacao": {"id": ID, "nome": "Nome do grupo de opções."},
    "variacao": {"id": ID, "produto_id": "Produto da opção.", "tipo_id": "Tipo da opção.", "nome": "Nome da opção, como Duplo.", "acrescimo": "Valor somado ao preço."},
    "adicional": {"id": ID, "nome": "Nome do adicional.", "preco": "Preço do adicional.", "ingrediente_id": "Ingrediente gasto pelo adicional (opcional).", "quantidade_ingrediente": "Quanto do ingrediente é gasto."},
    "produto_adicional": {"id": ID, "produto_id": "Produto.", "adicional_id": "Adicional que o produto aceita."},
    "combo": {"id": ID, "nome": "Nome do combo.", "descricao": "Descrição.", "preco": "Preço do combo.", "disponivel": "Se falso, não aparece em novos pedidos."},
    "item_combo": {"id": ID, "combo_id": "Combo.", "produto_id": "Produto incluído no combo.", "quantidade": "Quantidade do produto no combo."},
    "fornecedor": {"id": ID, "nome": "Nome da empresa.", "telefone": "Telefone.", "email": "E-mail."},
    "ingrediente": {"id": ID, "nome": "Nome do ingrediente.", "unidade": "Unidade de medida.", "quantidade_estoque": "Quantidade atual no estoque.", "estoque_minimo": "Abaixo disso, aparece alerta de estoque baixo.", "fornecedor_id": "Fornecedor do ingrediente."},
    "composicao_produto": {"id": ID, "produto_id": "Produto.", "ingrediente_id": "Ingrediente usado.", "quantidade": "Quanto do ingrediente vai em uma unidade do produto."},
    "movimentacao_estoque": {"id": ID, "ingrediente_id": "Ingrediente movimentado.", "tipo": "Entrada ou saída.", "quantidade": "Quantidade; deve ser maior que zero.", "pedido_id": "Pedido que gerou a saída (quando houver).", "observacao": "Observação.", "data": "Data e hora."},
    "cargo": {"id": ID, "nome": "Nome do cargo; também é o perfil de acesso.", "percentual_comissao": "Percentual de comissão sobre as vendas."},
    "funcionario": {"id": ID, "nome": "Nome.", "cpf": "CPF; não pode repetir.", "telefone": "Telefone.", "ativo": "Se falso, perde o acesso.", "usuario_id": "Login no sistema (tabela de usuários do Django)."},
    "historico_cargo": {"id": ID, "funcionario_id": "Funcionário.", "cargo_id": "Cargo exercido.", "data_inicio": "Início no cargo.", "data_fim": "Fim no cargo; vazio quando é o cargo atual."},
    "entregador": {"id": ID, "funcionario_id": "Funcionário que faz entregas.", "veiculo": "Tipo de veículo.", "placa": "Placa (opcional)."},
    "faixa_taxa_entrega": {"id": ID, "distancia_maxima_km": "Distância máxima da faixa.", "valor": "Taxa cobrada."},
    "entrega": {"id": ID, "pedido_id": "Pedido de delivery.", "endereco_id": "Endereço de entrega.", "entregador_id": "Entregador responsável.", "distancia_km": "Distância até o endereço.", "taxa": "Taxa cobrada.", "status": "Situação da entrega."},
    "pedido": {"id": "Código do pedido.", "tipo_atendimento": "Balcão, telefone ou aplicativo.", "modalidade": "Consumo no local, retirada ou delivery.", "cliente_id": "Cliente (obrigatório em aplicativo e delivery).", "mesa_id": "Mesa (obrigatória no consumo no local).", "atendente_id": "Atendente que recebeu o pedido.", "observacoes": "Observações.", "status": "Status atual.", "total": "Valor total: itens menos cupom mais taxa.", "criado_em": "Data e hora do pedido."},
    "item_pedido": {"id": ID, "pedido_id": "Pedido.", "produto_id": "Produto vendido (ou vazio, se for combo).", "combo_id": "Combo vendido (ou vazio, se for produto).", "quantidade": "Quantidade; deve ser maior que zero.", "preco_unitario": "Preço de uma unidade na venda, com variações e adicionais.", "observacao": "Observação, como sem cebola."},
    "item_pedido_variacao": {"id": ID, "item_id": "Item do pedido.", "variacao_id": "Variação escolhida."},
    "item_pedido_adicional": {"id": ID, "item_id": "Item do pedido.", "adicional_id": "Adicional escolhido."},
    "pagamento": {"id": ID, "pedido_id": "Pedido pago.", "forma": "Dinheiro, crédito, débito ou Pix.", "valor": "Valor pago nesta forma; maior que zero."},
    "historico_status": {"id": ID, "pedido_id": "Pedido.", "status": "Status aplicado.", "data_hora": "Momento da mudança.", "usuario_id": "Usuário que fez a mudança."},
    "avaliacao": {"id": ID, "pedido_id": "Pedido avaliado.", "nota": "Nota de 1 a 5.", "comentario": "Comentário.", "data": "Data da avaliação."},
    "promocao": {"id": ID, "nome": "Nome da promoção.", "descricao": "Descrição.", "data_inicio": "Início.", "data_fim": "Fim; promoções encerradas continuam registradas."},
    "promocao_produto": {"id": ID, "promocao_id": "Promoção.", "produto_id": "Produto em promoção.", "preco_promocional": "Preço durante a promoção."},
    "cupom": {"id": ID, "codigo": "Código do cupom; não pode repetir.", "tipo_desconto": "Valor em reais ou percentual.", "valor": "Valor ou percentual do desconto.", "data_inicio": "Início da validade.", "data_fim": "Fim da validade.", "ativo": "Permite desativar o cupom."},
    "utilizacao_cupom": {"id": ID, "pedido_id": "Pedido em que foi usado.", "cupom_id": "Cupom usado.", "cliente_id": "Cliente que usou.", "valor_desconto": "Desconto concedido."},
}

# coluna FK: (verbo, participação do lado "1", justificativa)
RELACOES = {
    "endereco.cliente_id": ("possui", "Parcial", "Um cliente pode ter vários endereços."),
    "ingrediente.fornecedor_id": ("fornece", "Parcial", "Um fornecedor fornece vários ingredientes."),
    "movimentacao_estoque.ingrediente_id": ("movimenta", "Parcial", "Cada ingrediente tem seu histórico de entradas e saídas."),
    "movimentacao_estoque.pedido_id": ("gera saída", "Parcial", "O preparo do pedido gera as saídas do estoque."),
    "adicional.ingrediente_id": ("gasta", "Parcial", "Um adicional pode gastar um ingrediente."),
    "produto.categoria_id": ("agrupa", "Parcial", "Uma categoria tem vários produtos."),
    "produto_adicional.produto_id": ("aceita", "Parcial", "Um produto aceita vários adicionais."),
    "produto_adicional.adicional_id": ("é aceito por", "Parcial", "Um adicional serve para vários produtos."),
    "composicao_produto.produto_id": ("usa", "Total", "Todo produto é feito de um ou mais ingredientes."),
    "composicao_produto.ingrediente_id": ("compõe", "Parcial", "Um ingrediente pode estar em vários produtos."),
    "variacao.produto_id": ("oferece", "Parcial", "Alguns produtos têm variações."),
    "variacao.tipo_id": ("classifica", "Parcial", "As variações são agrupadas por tipo."),
    "item_combo.combo_id": ("reúne", "Total", "Um combo reúne dois ou mais produtos."),
    "item_combo.produto_id": ("faz parte de", "Parcial", "Um produto pode estar em vários combos."),
    "funcionario.usuario_id": ("acessa como", "Parcial", "O funcionário pode ter um login (1:1)."),
    "historico_cargo.funcionario_id": ("exerce", "Total", "Um funcionário pode ter mais de um cargo ao longo do tempo."),
    "historico_cargo.cargo_id": ("é exercido em", "Parcial", "Um cargo pode ter vários funcionários."),
    "entregador.funcionario_id": ("especializa", "Parcial", "Só parte da equipe faz entregas (1:1)."),
    "promocao_produto.promocao_id": ("inclui", "Total", "Uma promoção vale para um ou mais produtos."),
    "promocao_produto.produto_id": ("participa de", "Parcial", "Um produto pode participar de várias promoções."),
    "pedido.cliente_id": ("faz", "Parcial", "Um cliente faz vários pedidos; o balcão pode não identificar o cliente."),
    "pedido.mesa_id": ("recebe", "Parcial", "Uma mesa recebe vários pedidos no dia."),
    "pedido.atendente_id": ("atende", "Parcial", "Todo pedido registra o atendente."),
    "item_pedido.pedido_id": ("contém", "Total", "Todo pedido tem pelo menos um item."),
    "item_pedido.produto_id": ("é vendido em", "Parcial", "O item é um produto ou um combo."),
    "item_pedido.combo_id": ("é vendido em", "Parcial", "O item é um produto ou um combo."),
    "item_pedido_variacao.item_id": ("tem", "Parcial", "Um item pode ter variações."),
    "item_pedido_variacao.variacao_id": ("é escolhida em", "Parcial", "Uma variação aparece em vários itens."),
    "item_pedido_adicional.item_id": ("tem", "Parcial", "Um item pode ter adicionais."),
    "item_pedido_adicional.adicional_id": ("é escolhido em", "Parcial", "Um adicional aparece em vários itens."),
    "pagamento.pedido_id": ("é pago por", "Total", "Um pedido pode ter várias formas de pagamento."),
    "historico_status.pedido_id": ("registra", "Total", "Cada mudança de status gera um registro."),
    "historico_status.usuario_id": ("altera", "Parcial", "Guarda quem mudou o status."),
    "entrega.pedido_id": ("gera", "Parcial", "Só pedidos de delivery têm entrega (1:1)."),
    "entrega.endereco_id": ("recebe", "Parcial", "A entrega vai para um endereço do cliente."),
    "entrega.entregador_id": ("realiza", "Parcial", "Um entregador faz várias entregas; cada entrega tem um entregador."),
    "utilizacao_cupom.pedido_id": ("usa", "Parcial", "Um pedido pode usar um cupom (1:1)."),
    "utilizacao_cupom.cupom_id": ("é usado em", "Parcial", "Um cupom é usado por vários clientes."),
    "utilizacao_cupom.cliente_id": ("utiliza", "Parcial", "Cada cliente usa um cupom só uma vez."),
    "avaliacao.pedido_id": ("recebe", "Parcial", "A avaliação é opcional (1:1)."),
}

REGRAS = [
    ("4.1", "Cliente obrigatório só em aplicativo e delivery", "pedido.cliente_id é opcional; o formulário exige nesses casos."),
    ("4.1", "Histórico de pedidos de cada cliente", "cliente 1:N pedido, mostrado na tela do cliente."),
    ("4.1", "Consumo no local usa uma mesa", "pedido.mesa_id, exigido no consumo no local."),
    ("4.2", "Categorias e preço-base", "Tabelas categoria e produto."),
    ("4.2", "Combos com preço próprio", "Tabelas combo e item_combo (pelo menos dois produtos)."),
    ("4.2", "Variações e adicionais com preço", "variacao, adicional e as tabelas dos itens escolhidos."),
    ("4.2", "Observações em cada item", "item_pedido.observacao."),
    ("4.3", "Pedido com um ou mais itens, de produto ou combo", "item_pedido com produto_id ou combo_id."),
    ("4.3", "Várias formas de pagamento", "Tabela pagamento (1:N); a soma precisa ser igual ao total."),
    ("4.3", "Horário de cada mudança de status", "Tabela historico_status; cada mudança cria uma nova linha."),
    ("4.3", "Cupom uma única vez por cliente", "utilizacao_cupom com restrição UNIQUE (cupom, cliente)."),
    ("4.3", "Avaliação opcional", "Tabela avaliacao (1:1 com pedido)."),
    ("4.4", "Um entregador por pedido de delivery", "Tabela entrega com entregador_id obrigatório."),
    ("4.4", "Taxa conforme a distância", "faixa_taxa_entrega e entrega.taxa."),
    ("4.5", "Mais de um cargo por funcionário, com período", "Tabela historico_cargo (N:N)."),
    ("4.5", "Atendente de cada pedido e comissão", "pedido.atendente_id e cargo.percentual_comissao."),
    ("4.6", "Ingredientes de cada produto", "Tabela composicao_produto (N:N)."),
    ("4.6", "Fornecedor do ingrediente", "ingrediente.fornecedor_id."),
    ("4.6", "Consumo estimado e histórico do estoque", "Relatório de consumo e tabela movimentacao_estoque."),
    ("4.7", "Promoções por período, guardando as encerradas", "promocao e promocao_produto."),
]

JUSTIFICATIVAS = [
    ("Por que Produto e Ingrediente são N:N",
     "Um produto usa vários ingredientes e um ingrediente aparece em vários produtos. Também é preciso guardar quanto de cada ingrediente vai no produto. Por isso existe a tabela associativa composicao_produto, com o atributo quantidade."),
    ("Por que Endereço é uma entidade e não um campo do cliente",
     "Um cliente pode ter vários endereços (casa, trabalho). Se fosse um campo, seria um atributo multivalorado, o que fere a 1ª Forma Normal."),
    ("Por que existe a tabela historico_cargo",
     "Uma pessoa pode acumular cargos e a lanchonete quer saber o período de cada um. Uma coluna cargo em funcionário guardaria um só cargo e perderia o histórico."),
    ("Por que o preço é copiado para item_pedido",
     "Se o preço do produto mudar depois, os pedidos antigos não podem mudar de valor. Por isso o preço do momento da venda fica em item_pedido.preco_unitario."),
    ("Por que o item do pedido tem produto_id e combo_id",
     "Cada item é um produto ou um combo. Duas chaves estrangeiras opcionais mantêm a integridade referencial com as duas tabelas, e o formulário garante que só uma seja preenchida."),
    ("Por que a utilização do cupom é uma tabela",
     "Ela liga cupom, cliente e pedido. Com a restrição UNIQUE (cupom, cliente), o próprio banco impede que o mesmo cliente use o mesmo cupom duas vezes."),
    ("Por que Entregador é uma especialização 1:1 de Funcionário",
     "Veículo e placa só fazem sentido para quem entrega. Colocar esses campos em funcionário deixaria a maioria das linhas vazia."),
]

CSS = """
@page { size: A4; margin: 18mm 15mm; }
body { font: 10.5pt/1.5 'Segoe UI', Arial, sans-serif; color: #1C1D20; }
h1 { font-size: 24pt; margin: 0; } h2 { font-size: 15pt; margin: 22pt 0 6pt; border-bottom: 2px solid #F59E0B; padding-bottom: 3pt; break-after: avoid; }
h3 { font-size: 11.5pt; margin: 12pt 0 2pt; break-after: avoid; } p { margin: 4pt 0 8pt; }
table { width: 100%; border-collapse: collapse; margin: 6pt 0 10pt; font-size: 9pt; } th { background: #202124; color: #fff; text-align: left; padding: 4pt 6pt; }
td { border-bottom: 1px solid #DDD; padding: 3.5pt 6pt; vertical-align: top; } tr { break-inside: avoid; } thead { display: table-header-group; }
.capa { background: #202124; color: #fff; padding: 20pt; border-radius: 8pt; } .capa p { color: #CCC; margin: 0; }
.rel p { margin: 2pt 0; font-size: 9.5pt; } img { width: 100%; border: 1px solid #DDD; margin: 6pt 0 12pt; } i { color: #92400E; }
"""

MODELOS = {m._meta.db_table: m for m in apps.get_models(include_auto_created=True) if m._meta.db_table in ENTIDADES}
assert set(MODELOS) == set(ENTIDADES), set(ENTIDADES) ^ set(MODELOS)
ORDEM = list(ENTIDADES)


def colunas(tabela):
    resultado = []
    for campo in MODELOS[tabela]._meta.local_fields:
        tipo = campo.db_type(connection)
        if campo.is_relation:
            tipo = "integer" if campo.related_model._meta.db_table == "auth_user" else "bigint"
        if isinstance(campo, models.AutoField):
            tipo = "bigint identity" if isinstance(campo, models.BigAutoField) else "integer identity"
        chave = []
        if campo.primary_key:
            chave.append("PK")
        if campo.is_relation:
            chave.append(f"FK → {campo.related_model._meta.db_table}.id")
        if campo.unique and not campo.primary_key:
            chave.append("Única")
        base, _, tamanho = tipo.partition("(")
        resultado.append({
            "coluna": campo.column, "tipo": base, "tamanho": tamanho.rstrip(")").replace(" ", "") or "-",
            "chave": "; ".join(chave) or "-", "obrigatorio": "Não" if (campo.null or campo.blank) else "Sim",
            "valores": ", ".join(str(v) for v, _ in campo.choices) if campo.choices else "-",
            "descricao": DESCRICOES[tabela][campo.column], "campo": campo,
        })
    assert len(resultado) == len(DESCRICOES[tabela]), tabela
    return resultado


def restricoes(tabela):
    with connection.cursor() as cursor:
        cursor.execute("SELECT conname, contype::text, pg_get_constraintdef(oid) FROM pg_constraint "
                       "WHERE conrelid = %s::regclass AND contype IN ('u', 'c') ORDER BY conname", [tabela])
        return [(n, "Única" if t == "u" else "Verificação (CHECK)", d) for n, t, d in cursor.fetchall()]


FKS = []
for tabela in ORDEM:
    for item in colunas(tabela):
        if item["campo"].is_relation:
            FKS.append((tabela, item["campo"], *RELACOES[f"{tabela}.{item['coluna']}"]))
assert len(FKS) == len(RELACOES), len(FKS)


def gerar_dicionario():
    livro = Workbook()
    aba = livro.active
    aba.title = "Dicionário de dados"
    preto, branco = PatternFill("solid", fgColor="202124"), Font(bold=True, color="FFFFFF")
    linha = 1
    for tabela in ORDEM:
        aba.cell(linha, 1, f"Tabela {tabela} ({ENTIDADES[tabela][0]}): {ENTIDADES[tabela][1]}").font = Font(bold=True, size=12)
        linha += 1
        for i, titulo in enumerate(["Atributo", "Tipo", "Tamanho", "Chave", "Obrigatório", "Valores permitidos", "Descrição"], 1):
            celula = aba.cell(linha, i, titulo)
            celula.fill, celula.font = preto, branco
        for c in colunas(tabela):
            linha += 1
            for i, chave in enumerate(["coluna", "tipo", "tamanho", "chave", "obrigatorio", "valores", "descricao"], 1):
                aba.cell(linha, i, c[chave]).alignment = Alignment(wrap_text=True, vertical="top")
        for nome, tipo, definicao in restricoes(tabela):
            linha += 1
            aba.cell(linha, 1, f"Restrição: {nome}")
            aba.cell(linha, 4, tipo)
            aba.cell(linha, 7, definicao)
        linha += 2
    for coluna, largura in zip("ABCDEFG", (28, 18, 10, 32, 12, 34, 60)):
        aba.column_dimensions[coluna].width = largura
    livro.save(SAIDA / "03_dicionario_de_dados.xlsx")


def mermaid(tabelas):
    linhas = ["erDiagram"]
    externas = set()
    for tabela, campo, verbo, participacao, _ in FKS:
        destino = campo.related_model._meta.db_table
        if tabela not in tabelas and destino not in tabelas:
            continue
        esquerda = "|o" if campo.null else "||"
        direita = "o|" if campo.one_to_one else ("|{" if participacao == "Total" else "o{")
        linhas.append(f'    {destino} {esquerda}--{direita} {tabela} : "{verbo}"')
        externas.update({tabela, destino} - set(tabelas))
    for tabela in tabelas:
        linhas.append(f"    {tabela} {{")
        for c in colunas(tabela):
            tipo = c["tipo"].replace(" ", "_") + ("" if c["tamanho"] == "-" else "_" + c["tamanho"].replace(",", "_"))
            marcas = ", ".join(m for m, t in (("PK", "PK"), ("FK", "FK"), ("UK", "Única")) if t in c["chave"])
            linhas.append(f"        {tipo} {c['coluna']} {marcas}".rstrip())
        linhas.append("    }")
    if "auth_user" in externas:
        linhas += ["    auth_user {", "        integer id PK", "        varchar_150 username UK", "    }"]
    return "\n".join(linhas)


def gerar_der(navegador):
    pagina = navegador.new_page(viewport={"width": 1600, "height": 1000})
    pagina.set_content("<!doctype html><body style='margin:0;background:#fff'><div id='d'></div></body>")
    pagina.add_script_tag(path=str(MERMAID))
    pagina.evaluate("""mermaid.initialize({startOnLoad:false, theme:'base', maxTextSize:500000, themeVariables:{
      primaryColor:'#FFF7E6', primaryBorderColor:'#B45309', lineColor:'#55585F', fontFamily:'Segoe UI, Arial',
      fontSize:'15px'}, er:{useMaxWidth:false}})""")

    def desenhar(codigo):
        return pagina.evaluate("""async (codigo) => {
          const {svg} = await mermaid.render('der' + Date.now(), codigo);
          const d = document.getElementById('d'); d.innerHTML = svg;
          const s = d.querySelector('svg'); const v = s.viewBox.baseVal;
          s.setAttribute('width', v.width); s.setAttribute('height', v.height); s.style.maxWidth = 'none';
          return {w: Math.ceil(v.width), h: Math.ceil(v.height)};
        }""", codigo)

    medida = desenhar(mermaid(ORDEM))
    pagina.pdf(path=SAIDA / "02_DER_completo.pdf", width=f"{medida['w'] + 40}px", height=f"{medida['h'] + 40}px",
               print_background=True, page_ranges="1")
    pagina.locator("#d svg").screenshot(path=SAIDA / "02_DER_completo.png")
    for chave, titulo in DOMINIOS.items():
        desenhar(mermaid([t for t in ORDEM if ENTIDADES[t][2] == chave]))
        pagina.locator("#d svg").screenshot(path=SAIDA / f"02_DER_{chave}.png")
    pagina.close()
    return medida


def tabela_html(titulos, linhas):
    cabeca = "".join(f"<th>{E(t)}</th>" for t in titulos)
    corpo = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in l) + "</tr>" for l in linhas)
    return f"<table><thead><tr>{cabeca}</tr></thead><tbody>{corpo}</tbody></table>"


def relacional(tabela):
    partes = []
    for c in colunas(tabela):
        nome = c["coluna"]
        partes.append(f"<u>{nome}</u>" if "PK" in c["chave"] else (f"<i>{nome}</i>" if "FK" in c["chave"] else nome))
    return f"<p><b>{tabela}</b>({', '.join(partes)})</p>"


def gerar_documento(navegador):
    relacoes = [
        [f"{c.related_model._meta.db_table} <b>{E(v)}</b> {t}", "1:1" if c.one_to_one else "1:N",
         f"{c.related_model._meta.db_table}: {p}<br>{t}: {'Parcial' if c.null else 'Total'}", E(j)]
        for t, c, v, p, j in FKS
    ]
    n_n = [[f"<b>{t}</b>", E(ENTIDADES[t][1])] for t in ORDEM if ENTIDADES[t][0] == "Associativa"]
    imagens = "".join(
        f"<h3>{E(titulo)}</h3><img src='{(SAIDA / f'02_DER_{chave}.png').resolve().as_uri()}'>"
        for chave, titulo in DOMINIOS.items()
    )
    corpo = f"""
    <div class='capa'><h1>Sabor &amp; Cia</h1><p>Modelo Entidade-Relacionamento, modelo lógico e justificativas</p></div>
    <p>Este documento foi gerado a partir do banco de dados do próprio sistema, para que o MER, o DER, o dicionário de dados e o modelo lógico sejam iguais ao que foi implementado. São {len(ORDEM)} tabelas.</p>
    <h2>1. Regras de negócio atendidas</h2>{tabela_html(["Seção", "Regra", "Como o modelo atende"], [[a, E(b), E(c)] for a, b, c in REGRAS])}
    <h2>2. Entidades</h2>{tabela_html(["Entidade", "Tipo", "Significado"], [[f"<b>{t}</b>", ENTIDADES[t][0], E(ENTIDADES[t][1])] for t in ORDEM])}
    <h2>3. Relacionamentos</h2>
    <h3>Relacionamentos N:N (resolvidos com entidades associativas)</h3>{tabela_html(["Tabela associativa", "O que liga"], n_n)}
    <h3>Cardinalidade e participação</h3>
    {tabela_html(["Relacionamento", "Cardinalidade", "Participação", "Justificativa"], relacoes)}
    <h2>4. Tipos de atributos</h2>{tabela_html(["Tipo", "Exemplos"], [
        ["Chave primária", "id em todas as tabelas"],
        ["Chave candidata (única)", "cliente.telefone, funcionario.cpf, produto.nome, mesa.numero, cupom.codigo"],
        ["Composto", "Endereço: rua, número, complemento, bairro e cidade"],
        ["Multivalorado", "Endereços do cliente, cargos do funcionário e pagamentos do pedido, transformados em tabelas"],
        ["Derivado", "Subtotal do item e estoque baixo (calculados); total do pedido (gravado para fechar o valor da venda)"],
    ])}
    <h2>5. DER (notação Pé-de-Galinha)</h2><p>O DER completo está no arquivo 02_DER_completo.pdf. Abaixo, o DER dividido por assunto.</p>{imagens}
    <h2>6. Modelo lógico</h2><p><u>sublinhado</u> = chave primária; <i>itálico</i> = chave estrangeira. O script completo está em 04_modelo_logico_DDL.sql.</p>
    <div class='rel'>{''.join(relacional(t) for t in ORDEM)}</div>
    <h2>7. Normalização</h2>
    <h3>1ª Forma Normal</h3><p>Todos os campos guardam um único valor. Endereços, cargos, itens, pagamentos e ingredientes, que se repetiriam, estão em tabelas próprias.</p>
    <h3>2ª Forma Normal</h3><p>Todas as tabelas têm chave primária simples (id), então nenhum campo depende de só uma parte da chave.</p>
    <h3>3ª Forma Normal</h3><p>Nenhum campo depende de outro campo que não seja a chave. Por exemplo, o nome da categoria fica só em categoria, e o produto guarda apenas categoria_id. O total do pedido e o preço do item são cópias intencionais, explicadas nas justificativas: registram o valor no momento da venda.</p>
    <h2>8. Justificativas técnicas</h2>{''.join(f'<h3>{i}. {E(t)}</h3><p>{E(d)}</p>' for i, (t, d) in enumerate(JUSTIFICATIVAS, 1))}
    """
    pagina = navegador.new_page()
    pagina.set_content(f"<!doctype html><html lang='pt-BR'><head><meta charset='utf-8'><style>{CSS}</style></head><body>{corpo}</body></html>")
    pagina.wait_for_load_state("load")
    pagina.pdf(path=SAIDA / "01_MER_e_justificativas.pdf", format="A4", print_background=True)
    pagina.close()


gerar_dicionario()
with sync_playwright() as p:
    navegador = p.chromium.launch(channel="msedge", headless=True)
    print("DER completo:", gerar_der(navegador))
    gerar_documento(navegador)
    navegador.close()
print("tabelas:", len(ORDEM), "| chaves estrangeiras:", len(FKS))
