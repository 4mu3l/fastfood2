# Sabor & Cia | Gestão

Sistema web de gestão de pedidos, estoque, equipe e entregas da Lanchonete Sabor & Cia, desenvolvido para a Situação de Aprendizagem de Banco de Dados.

## Início rápido

Com Docker e Docker Compose instalados, execute na pasta `sistema/`:

```bash
docker compose up --build
```

Acesse `http://localhost:8000`. Em outra máquina da rede, use `http://IP_DO_SERVIDOR:8000`.

O pacote de entrega já traz um arquivo `.env`. Se ele não existir, crie-o antes de subir os containers e troque `POSTGRES_PASSWORD` e `SECRET_KEY`:

```bash
cp .env.example .env
```

### Usuários de demonstração

A senha de todos é `Sabor@Demo2026`, definida em `DEMO_PASSWORD`.

| Usuário | Perfil | Tela inicial |
|---|---|---|
| `gerente` | Administrador/Gerente, também atendente | Dashboard |
| `atendente`, `atendente2` | Atendente | Novo pedido |
| `cozinheiro` | Cozinheiro | Acompanhamento |
| `entregador`, `entregador2` | Entregador | Acompanhamento das próprias entregas |

Cupons para teste: `BEMVINDO10` (10%) e `FRETE5` (R$ 5,00).

## Tecnologias

| Camada | Tecnologia |
|---|---|
| Backend | Python 3.14, Django 5.2 LTS, Django ORM, Gunicorn |
| Banco de dados | PostgreSQL 17, driver psycopg 3 |
| Frontend | Django Templates, HTML5, CSS3, JavaScript puro com `fetch` |
| Bibliotecas locais | Chart.js, Lucide Icons, fonte Inter (funcionam sem internet) |
| Implantação | Docker, Docker Compose, WhiteNoise |

## Arquitetura

```text
Navegador ──HTTP──> container web (Django + Gunicorn) ──rede interna──> container db (PostgreSQL)
                         │                                                    │
                    volume media_data                                  volume postgres_data
```

- O container `web` serve a aplicação, os arquivos estáticos e as imagens enviadas.
- O container `db` não publica portas no servidor. O backend o acessa pelo nome de serviço `db`.
- As regras de negócio ficam nos módulos `services.py`, com `transaction.atomic()` nas operações compostas.
- As regras críticas também são garantidas no banco, com `CHECK`, `UNIQUE` parcial, chaves estrangeiras e gatilhos.

## Estrutura de diretórios

```text
sistema/
├── config/              configurações, rotas, WSGI e ASGI
├── apps/
│   ├── core/            autenticação, perfis, dashboard, relatórios e CRUD genérico
│   ├── clientes/        clientes e endereços
│   ├── cardapio/        categorias, produtos, variações, adicionais e combos
│   ├── pedidos/         mesas, pedidos, itens, status e avaliações
│   ├── pagamentos/      pagamentos e estornos
│   ├── entregas/        entregadores, entregas e faixas de taxa
│   ├── estoque/         fornecedores, ingredientes e movimentações
│   ├── funcionarios/    funcionários, cargos e histórico
│   └── promocoes/       promoções e cupons
├── database/ddl.sql     esquema exportado do PostgreSQL
├── docker/entrypoint.sh inicialização do container
├── templates/           páginas Django
├── static/              CSS, JavaScript, imagens e bibliotecas
├── Dockerfile
├── docker-compose.yml
└── .env.example
```

## Modelagem do banco

São 32 tabelas de negócio normalizadas até a 3FN. Os artefatos estão na pasta `modelagem/` da entrega:

| Arquivo | Conteúdo |
|---|---|
| `01_MER_e_justificativas.pdf` | Entidades, relacionamentos, modelo lógico, normalização e justificativas |
| `02_DER_completo.pdf` e `.png` | DER em notação Pé-de-Galinha |
| `02_DER_*.png` | DER separado por domínio, para leitura |
| `03_dicionario_de_dados.xlsx` | Atributos, tipos, chaves e restrições de cada tabela |
| `04_modelo_logico_DDL.sql` | Script DDL do PostgreSQL |

O script DDL é gerado pelo `pg_dump` e deve ser aplicado com `psql`, em um banco vazio. No sistema, o esquema é criado pelas migrations.

## Funcionalidades

- **Dashboard:** indicadores do dia, vendas por período, produtos mais vendidos, status, estoque baixo e últimos pedidos.
- **Clientes:** cadastro, vários endereços e histórico de pedidos.
- **Cardápio:** categorias, produtos com imagem e composição, variações, adicionais e combos.
- **Pedidos:** balcão, telefone e aplicativo; consumo no local, retirada e delivery; total calculado no servidor.
- **Acompanhamento:** quadro por status com atualização automática e histórico permanente.
- **Pagamentos:** várias formas no mesmo pedido, validação de saldo e estorno.
- **Entregas:** entregadores, taxa por distância, responsável e status do trajeto.
- **Equipe:** funcionários, acúmulo de cargos, períodos de exercício e perfis de acesso.
- **Estoque:** ingredientes, fornecedores, composição, movimentações e baixa única por pedido.
- **Promoções e cupons:** validade, preço ou percentual, histórico e um uso de cupom por cliente.
- **Relatórios:** produtos mais vendidos, comissões por atendente e consumo estimado de ingredientes.

### Regras de operação adotadas

- O estoque é baixado quando o pedido entra em preparo. Cancelar depois disso não devolve os insumos, pois já foram usados.
- O entregador pode ser definido depois do registro, mas o pedido não sai para entrega sem ele.
- O pedido só é concluído quando os pagamentos somam exatamente o total.
- Cancelar um pedido estorna pagamentos e libera o cupom, mantendo os registros.

## Variáveis de ambiente

| Variável | Finalidade |
|---|---|
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | Banco e credenciais |
| `DB_HOST`, `DB_PORT` | Conexão; no Docker, `DB_HOST=db` |
| `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS` | Configuração do Django |
| `CSRF_TRUSTED_ORIGINS` | Origens confiáveis, se houver HTTPS ou proxy |
| `APP_PORT` | Porta publicada no servidor |
| `SEED_DEMO`, `DEMO_PASSWORD` | Carga dos dados demonstrativos |

## Comandos úteis no Docker

```bash
docker compose ps
docker compose logs -f web
docker compose exec web python manage.py test
docker compose exec web python manage.py migrate
docker compose exec web python manage.py makemigrations --check
docker compose exec web python manage.py createsuperuser
docker compose down
```

`docker compose down` preserva os dados. Para apagar também os volumes, use `docker compose down -v`.

## Execução local sem Docker

É necessário ter Python 3.12 ou superior e um PostgreSQL em execução. Crie o `.env` e ajuste `DB_HOST=localhost`, além das credenciais do seu banco. O usuário precisa da permissão `CREATEDB` para rodar os testes.

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py carregar_demo
python manage.py runserver
```

No Linux ou macOS, ative o ambiente com `source .venv/bin/activate`.

## Testes

```bash
python manage.py test
```

Os testes rodam em PostgreSQL e cobrem cadastros, pedidos, cálculos, pagamentos, status, histórico, cupons, composição, estoque e permissões. O teste de conexão pelo nome do serviço `db` é executado apenas dentro do Docker Compose.
