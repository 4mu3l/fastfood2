from decimal import Decimal

from django import forms
from django.forms import BaseInlineFormSet, inlineformset_factory

from apps.core.forms import ModeloForm
from apps.core.utils import formatar_brl

from .models import Adicional, Categoria, Combo, ComposicaoProduto, ItemCombo, Produto, TipoVariacao, Variacao


class CategoriaForm(ModeloForm):
    class Meta:
        model = Categoria
        fields = ["nome", "descricao", "ordem"]


class ProdutoForm(ModeloForm):
    class Meta:
        model = Produto
        fields = ["nome", "categoria", "preco_base", "disponivel", "descricao", "imagem", "adicionais"]
        widgets = {"adicionais": forms.CheckboxSelectMultiple}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["adicionais"].queryset = Adicional.objects.filter(ativo=True)
        self.fields["adicionais"].required = False


class LinhasUnicasFormSet(BaseInlineFormSet):
    campo_unico = ""
    mensagem_duplicado = ""

    def linhas_validas(self):
        return [
            f.cleaned_data for f in self.forms
            if getattr(f, "cleaned_data", None) and not f.cleaned_data.get("DELETE") and f.cleaned_data.get(self.campo_unico)
        ]

    def clean(self):
        super().clean()
        vistos = set()
        for linha in self.linhas_validas():
            valor = linha[self.campo_unico]
            if valor.pk in vistos:
                raise forms.ValidationError(self.mensagem_duplicado.format(valor))
            vistos.add(valor.pk)


class ComposicaoBaseFormSet(LinhasUnicasFormSet):
    campo_unico = "ingrediente"
    mensagem_duplicado = "O ingrediente {} foi informado mais de uma vez."


class ComposicaoForm(ModeloForm):
    class Meta:
        model = ComposicaoProduto
        fields = ["ingrediente", "quantidade"]


ComposicaoFormSet = inlineformset_factory(
    Produto, ComposicaoProduto, form=ComposicaoForm, formset=ComposicaoBaseFormSet,
    extra=0, min_num=1, validate_min=True, can_delete=True,
)


class ComboForm(ModeloForm):
    class Meta:
        model = Combo
        fields = ["nome", "preco_promocional", "disponivel", "descricao", "imagem"]


class ItemComboForm(ModeloForm):
    class Meta:
        model = ItemCombo
        fields = ["produto", "quantidade"]


class ItemComboBaseFormSet(LinhasUnicasFormSet):
    campo_unico = "produto"
    mensagem_duplicado = "O produto {} foi informado mais de uma vez."

    def clean(self):
        super().clean()
        linhas = self.linhas_validas()
        if len(linhas) < 2:
            raise forms.ValidationError("Um combo precisa reunir pelo menos dois produtos.")
        soma = sum((l["produto"].preco_base * l["quantidade"] for l in linhas), Decimal("0"))
        preco = self.instance.preco_promocional
        if preco is not None and preco >= soma:
            raise forms.ValidationError(
                f"O preço promocional deve ser menor que a soma dos produtos ({formatar_brl(soma)})."
            )


ItemComboFormSet = inlineformset_factory(
    Combo, ItemCombo, form=ItemComboForm, formset=ItemComboBaseFormSet,
    extra=0, min_num=2, validate_min=True, can_delete=True,
)


class TipoVariacaoForm(ModeloForm):
    class Meta:
        model = TipoVariacao
        fields = ["nome", "obrigatorio"]


class VariacaoForm(ModeloForm):
    class Meta:
        model = Variacao
        fields = ["produto", "tipo", "nome", "ajuste_preco", "ativa"]


class AdicionalForm(ModeloForm):
    class Meta:
        model = Adicional
        fields = ["nome", "preco", "ativo", "ingrediente", "quantidade_ingrediente"]

    def clean(self):
        dados = super().clean()
        ingrediente, quantidade = dados.get("ingrediente"), dados.get("quantidade_ingrediente")
        if ingrediente and not quantidade:
            self.add_error("quantidade_ingrediente", "Informe quanto do ingrediente é consumido.")
        if quantidade and not ingrediente:
            self.add_error("ingrediente", "Selecione o ingrediente consumido.")
        return dados
