from decimal import Decimal

from django.db import migrations

CARGOS = [
    ("Gerente", "Gerente", "Administra a operação da lanchonete", Decimal("0")),
    ("Atendente", "Atendente", "Recebe pedidos no balcão, telefone e aplicativo", Decimal("2")),
    ("Cozinheiro", "Cozinheiro", "Prepara os pedidos e controla o estoque", Decimal("0")),
    ("Entregador", "Entregador", "Realiza as entregas", Decimal("0")),
]


def criar(apps, schema_editor):
    Cargo = apps.get_model("funcionarios", "Cargo")
    for nome, perfil, descricao, comissao in CARGOS:
        Cargo.objects.get_or_create(
            nome=nome, defaults={"perfil": perfil, "descricao": descricao, "percentual_comissao": comissao}
        )


class Migration(migrations.Migration):
    dependencies = [("funcionarios", "0001_initial")]
    operations = [migrations.RunPython(criar, migrations.RunPython.noop)]
