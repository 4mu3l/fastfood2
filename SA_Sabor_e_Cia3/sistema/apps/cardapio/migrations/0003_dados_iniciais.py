from django.db import migrations

CATEGORIAS = [
    ("Lanches", "Hambúrgueres e sanduíches", 1),
    ("Bebidas", "Refrigerantes, sucos e água", 2),
    ("Porções", "Para compartilhar", 3),
    ("Sobremesas", "Doces da casa", 4),
]
TIPOS = [("Tamanho", True), ("Ponto da carne", True)]


def criar(apps, schema_editor):
    Categoria = apps.get_model("cardapio", "Categoria")
    TipoVariacao = apps.get_model("cardapio", "TipoVariacao")
    for nome, descricao, ordem in CATEGORIAS:
        Categoria.objects.get_or_create(nome=nome, defaults={"descricao": descricao, "ordem": ordem})
    for nome, obrigatorio in TIPOS:
        TipoVariacao.objects.get_or_create(nome=nome, defaults={"obrigatorio": obrigatorio})


class Migration(migrations.Migration):
    dependencies = [("cardapio", "0002_initial")]
    operations = [migrations.RunPython(criar, migrations.RunPython.noop)]
