from django.db import migrations

CRIAR = """
CREATE OR REPLACE FUNCTION impedir_alteracao_historico() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION 'Registros de % são imutáveis.', TG_TABLE_NAME USING ERRCODE = '23514';
END;
$$ LANGUAGE plpgsql;
CREATE TRIGGER historico_status_imutavel BEFORE UPDATE OR DELETE ON historico_status
FOR EACH ROW EXECUTE FUNCTION impedir_alteracao_historico();
"""
REMOVER = "DROP TRIGGER IF EXISTS historico_status_imutavel ON historico_status;"


class Migration(migrations.Migration):
    dependencies = [("pedidos", "0002_initial")]
    operations = [migrations.RunSQL(CRIAR, REMOVER)]
