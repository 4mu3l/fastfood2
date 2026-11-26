from django.db import migrations

CRIAR = """
CREATE OR REPLACE FUNCTION impedir_alteracao_historico() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'Registros de % são imutáveis.', TG_TABLE_NAME USING ERRCODE = '23514';
END;
$$ LANGUAGE plpgsql;
CREATE TRIGGER movimentacao_estoque_imutavel BEFORE UPDATE OR DELETE ON movimentacao_estoque
FOR EACH ROW EXECUTE FUNCTION impedir_alteracao_historico();
"""
REMOVER = "DROP TRIGGER IF EXISTS movimentacao_estoque_imutavel ON movimentacao_estoque;"


class Migration(migrations.Migration):
    dependencies = [("estoque", "0002_initial")]
    operations = [migrations.RunSQL(CRIAR, REMOVER)]
