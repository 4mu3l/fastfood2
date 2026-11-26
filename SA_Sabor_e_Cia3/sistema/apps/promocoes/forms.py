from django import forms
from django.forms import BaseInlineFormSet, inlineformset_factory

from apps.core.forms import ModeloForm

from .models import Cupom, Promocao, PromocaoProduto, TipoDesconto


class PeriodoMixin:
    def clean(self):
        dados = super().clean()
        inicio, fim = dados.get("data_inicio"), dados.get("data_fim")
        if inicio and fim and fim <= inicio:
            self.add_error("data_fim", "O término deve ser posterior ao início.")
        return dados


class CupomForm(PeriodoMixin, ModeloForm):
    class Meta:
        model = Cupom
        fields = ["codigo", "tipo_desconto", "valor", "data_inicio", "data_fim", "ativo"]

    def clean_codigo(self):
        codigo = self.cleaned_data["codigo"].strip().upper()
        if Cupom.objects.filter(codigo=codigo).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("Já existe um cupom com este código.")
        return codigo

    def clean(self):
        dados = super().clean()
        if dados.get("tipo_desconto") == TipoDesconto.PERCENTUAL and (dados.get("valor") or 0) > 100:
            self.add_error("valor", "O percentual não pode passar de 100.")
        return dados


class PromocaoForm(PeriodoMixin, ModeloForm):
    class Meta:
        model = Promocao
        fields = ["nome", "data_inicio", "data_fim", "descricao"]


class PromocaoProdutoForm(ModeloForm):
    class Meta:
        model = PromocaoProduto
        fields = ["produto", "preco_promocional", "percentual_desconto"]

    def clean(self):
        dados = super().clean()
        if dados.get("DELETE"):
            return dados
        preco, percentual = dados.get("preco_promocional"), dados.get("percentual_desconto")
        if bool(preco) == bool(percentual):
            raise forms.ValidationError("Informe o preço promocional ou o percentual, apenas um deles.")
        return dados


class PromocaoProdutoBaseFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        vistos = set()
        for form in self.forms:
            dados = getattr(form, "cleaned_data", None)
            if not dados or dados.get("DELETE") or not dados.get("produto"):
                continue
            if dados["produto"].pk in vistos:
                raise forms.ValidationError(f"O produto {dados['produto']} foi informado mais de uma vez.")
            vistos.add(dados["produto"].pk)


PromocaoProdutoFormSet = inlineformset_factory(
    Promocao, PromocaoProduto, form=PromocaoProdutoForm, formset=PromocaoProdutoBaseFormSet,
    extra=0, min_num=1, validate_min=True, can_delete=True,
)
