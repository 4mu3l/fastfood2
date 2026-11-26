from apps.core.forms import ModeloForm

from .models import Fornecedor, Ingrediente, MovimentacaoEstoque, TipoMovimentacao


class FornecedorForm(ModeloForm):
    class Meta:
        model = Fornecedor
        fields = ["nome", "cnpj", "telefone", "email"]


class IngredienteForm(ModeloForm):
    class Meta:
        model = Ingrediente
        fields = ["nome", "unidade", "fornecedor", "quantidade_estoque", "estoque_minimo"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        campo = self.fields["quantidade_estoque"]
        if self.instance.pk:
            # Após o cadastro, o saldo só muda por movimentações auditáveis.
            campo.disabled = True
            campo.help_text = "Para alterar o saldo, registre uma movimentação."
        else:
            campo.label = "quantidade inicial"


class MovimentacaoForm(ModeloForm):
    class Meta:
        model = MovimentacaoEstoque
        fields = ["ingrediente", "tipo", "quantidade", "observacao"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["tipo"].choices = [
            c for c in TipoMovimentacao.choices if c[0] != TipoMovimentacao.SAIDA_PEDIDO
        ]
