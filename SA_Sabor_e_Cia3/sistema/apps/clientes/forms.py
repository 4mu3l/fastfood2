from django import forms
from django.forms import BaseInlineFormSet, inlineformset_factory

from apps.core.forms import ModeloForm

from .models import Cliente, Endereco


class ClienteForm(ModeloForm):
    class Meta:
        model = Cliente
        fields = ["nome", "telefone", "email"]


class EnderecoForm(ModeloForm):
    class Meta:
        model = Endereco
        fields = ["apelido", "cep", "logradouro", "numero", "complemento", "bairro", "cidade", "uf", "principal"]
        widgets = {"uf": forms.TextInput(attrs={"maxlength": 2, "style": "text-transform:uppercase"})}

    def clean_uf(self):
        uf = self.cleaned_data["uf"].upper()
        if len(uf) != 2 or not uf.isalpha():
            raise forms.ValidationError("Informe a sigla do estado com duas letras.")
        return uf


class EnderecoBaseFormSet(BaseInlineFormSet):
    """Preserva endereços usados em entregas: editar gera nova versão e excluir desativa."""

    def get_queryset(self):
        return super().get_queryset().filter(ativo=True)

    def clean(self):
        super().clean()
        principais = [
            f for f in self.forms
            if getattr(f, "cleaned_data", None) and not f.cleaned_data.get("DELETE") and f.cleaned_data.get("principal")
        ]
        if len(principais) > 1:
            raise forms.ValidationError("Marque apenas um endereço como principal.")

    def save_existing(self, form, obj, commit=True):
        if obj.pk and obj.entregas.exists():
            Endereco.objects.filter(pk=obj.pk).update(ativo=False, principal=False)
            novo = form.save(commit=False)
            novo.pk = None
            novo._state.adding = True
            novo.save()
            self._substituidos[form] = novo
            return novo
        return super().save_existing(form, obj, commit)

    def delete_existing(self, obj, commit=True):
        if obj.entregas.exists():
            Endereco.objects.filter(pk=obj.pk).update(ativo=False, principal=False)
        else:
            super().delete_existing(obj, commit)

    def save(self, commit=True):
        self._substituidos = {}
        escolhido = next(
            (f for f in self.forms if getattr(f, "cleaned_data", None)
             and not f.cleaned_data.get("DELETE") and f.cleaned_data.get("principal")),
            None,
        )
        Endereco.objects.filter(cliente=self.instance, ativo=True).update(principal=False)
        for form in self.forms:
            form.instance.principal = False
        resultado = super().save(commit)
        alvo = self._substituidos.get(escolhido, escolhido.instance if escolhido else None)
        if alvo is None or alvo.pk is None:
            alvo = self.instance.enderecos.filter(ativo=True).first()
        if alvo is not None:
            Endereco.objects.filter(pk=alvo.pk).update(principal=True)
        return resultado


EnderecoFormSet = inlineformset_factory(
    Cliente, Endereco, form=EnderecoForm, formset=EnderecoBaseFormSet, extra=0, can_delete=True,
)
