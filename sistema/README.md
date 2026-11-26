# Sabor & Cia | Gestão

Sistema web de gestão da Lanchonete Sabor & Cia, feito para a Situação de Aprendizagem de Banco de Dados (SENAI).
Controla clientes, cardápio, combos, estoque, equipe, pedidos, pagamentos, entregas, promoções e cupons.

## Como executar (Docker)

Com o Docker Desktop aberto, dentro da pasta `sistema/`:

```bash
docker compose up --build
```

Depois, abra **http://localhost:8000** no navegador. Em outro computador da rede, use `http://IP_DO_SERVIDOR:8000`.

O arquivo `.env` já vem no pacote. Se ele não existir, copie o modelo e troque as senhas:

```bash
cp .env.example .env
```

### Usuários para teste

A senha de todos é **`Sabor@Demo2026`**.

| Usuário | Perfil | O que pode fazer |
|---|---|---|
| `gerente` | Gerente (também atendente) | Tudo |
| `atendente` | Atendente | Pedidos, clientes, entregas e avaliações |
| `cozinheiro` | Cozinheiro | Acompanhamento, ingredientes e movimentações de estoque |
| `entregador` | Entregador | Somente as próprias entregas |

Cupons para teste: `BEMVINDO10` (10%) e `FRETE5` (R$ 5,00).

## Tecnologias

- **Backend:** Python e Django
- **Banco de dados:** PostgreSQL (driver psycopg)
- **Frontend:** HTML, CSS e JavaScript puro (com `fetch`), Chart.js e ícones Lucide
- **Implantação:** Docker e Docker Compose (um container para o Django e outro para o PostgreSQL)

## Estrutura do projeto

```text
sistema/
├── config/                 configurações do Django (settings.py e urls.py)
├── lanchonete/             o aplicativo do sistema
│   ├── models.py           as 32 tabelas do banco
│   ├── forms.py            formulários e regras do pedido
│   ├── views.py            telas
│   ├── urls.py             endereços das páginas
│   ├── tests.py            testes automatizados
│   ├── migrations/         criação das tabelas no banco
│   └── management/commands/popular_banco.py   dados de exemplo
├── templates/              páginas HTML
├── static/                 CSS, JavaScript e bibliotecas
├── database/ddl.sql        script SQL do banco (gerado pelo pg_dump)
├── Dockerfile              imagem do container do Django
├── docker-compose.yml      os dois containers
└── .env.example            modelo das variáveis de ambiente
```

## Banco de dados

São **32 tabelas**, normalizadas até a 3ª Forma Normal. A documentação está na pasta `modelagem/` da entrega:

- `01_MER_e_justificativas.pdf`: entidades, relacionamentos, modelo lógico, normalização e justificativas
- `02_DER_completo.pdf` e as imagens `02_DER_*.png`: diagrama em notação Pé-de-Galinha
- `03_dicionario_de_dados.xlsx`: atributos, tipos, chaves e restrições de cada tabela
- `04_modelo_logico_DDL.sql`: script de criação das tabelas (deve ser executado com o `psql`)

Exemplos de relacionamentos:

- **1:N:** cliente → pedidos, categoria → produtos, pedido → pagamentos
- **N:N:** produto × ingrediente (`composicao_produto`), funcionário × cargo (`historico_cargo`), combo × produto (`item_combo`)
- **1:1:** pedido → entrega, pedido → avaliação, funcionário → entregador

## Regras de negócio implementadas

1. Delivery exige cliente, endereço e entregador.
2. Consumo no local exige mesa.
3. Pedidos por aplicativo exigem cliente cadastrado.
4. O pedido precisa ter pelo menos um item (produto ou combo).
5. O total é calculado no servidor: itens, variações, adicionais e promoções, menos o cupom, mais a taxa de entrega.
6. A soma dos pagamentos precisa ser igual ao total, e pode haver várias formas no mesmo pedido.
7. Cada cliente usa um cupom uma única vez (restrição UNIQUE no banco).
8. Promoções só valem dentro do período.
9. Cada mudança de status cria uma linha nova no histórico, com data e hora.
10. Quando o pedido entra em preparo, o estoque é descontado uma única vez.
11. Produtos e combos indisponíveis não aparecem em novos pedidos.

## Comandos úteis

```bash
docker compose exec web python manage.py test             # roda os testes
docker compose exec web python manage.py createsuperuser  # cria um administrador
docker compose down                                       # desliga (os dados continuam salvos)
docker compose down -v                                    # desliga e apaga os dados
```

## Executar sem Docker

É preciso ter Python e PostgreSQL instalados. No `.env`, troque `DB_HOST=db` por `DB_HOST=localhost` e ajuste o usuário e a senha do seu banco.

```bash
pip install -r requirements.txt
python manage.py migrate
python manage.py popular_banco
python manage.py runserver
```
