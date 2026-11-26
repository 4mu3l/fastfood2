from django.db import migrations

PERFIS = ["Gerente", "Atendente", "Cozinheiro", "Entregador"]
TIPOS_VARIACAO = ["Tamanho", "Ponto da carne"]
CATEGORIAS = ["Lanches", "Bebidas", "Porções", "Sobremesas"]


def criar_dados_iniciais(apps, schema_editor):
    """Cria os cargos, os grupos de acesso (um por cargo), as categorias e os tipos de variação."""
    Group = apps.get_model("auth", "Group")
    Cargo = apps.get_model("lanchonete", "Cargo")
    Categoria = apps.get_model("lanchonete", "Categoria")
    for nome in PERFIS:
        Group.objects.get_or_create(name=nome)
        Cargo.objects.get_or_create(nome=nome)
    TipoVariacao = apps.get_model("lanchonete", "TipoVariacao")
    for nome in TIPOS_VARIACAO:
        TipoVariacao.objects.get_or_create(nome=nome)
    for nome in CATEGORIAS:
        Categoria.objects.get_or_create(nome=nome)


class Migration(migrations.Migration):
    dependencies = [("lanchonete", "0001_initial"), ("auth", "0012_alter_user_first_name_max_length")]
    operations = [migrations.RunPython(criar_dados_iniciais, migrations.RunPython.noop)]
