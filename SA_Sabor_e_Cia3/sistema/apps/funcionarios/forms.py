from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.forms import BaseInlineFormSet, inlineformset_factory

from apps.core.forms import ModeloForm

from .models import Cargo, Funcionario, HistoricoCargo

Usuario = get_user_model()


class CargoForm(ModeloForm):
    class Meta:
        model = Cargo
        fields = ["nome", "perfil", "percentual_comissao", "descricao"]


class FuncionarioForm(ModeloForm):
    username = forms.CharField(label="usuário de acesso", max_length=150, required=False)
    senha = forms.CharField(
        label="senha", required=False, widget=forms.PasswordInput(render_value=False),
        help_text="Deixe em branco para manter a senha atual.",
    )

    class Meta:
        model = Funcionario
        fields = ["nome", "cpf", "telefone", "email", "data_admissao", "ativo"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.usuario_id:
            self.fields["username"].initial = self.instance.usuario.username

    def clean_username(self):
        nome = self.cleaned_data["username"].strip()
        if nome:
            existentes = Usuario.objects.filter(username__iexact=nome)
            if self.instance.usuario_id:
                existentes = existentes.exclude(pk=self.instance.usuario_id)
            if existentes.exists():
                raise forms.ValidationError("Este usuário já está em uso.")
        return nome

    def clean(self):
        dados = super().clean()
        nome, senha = dados.get("username"), dados.get("senha")
        if nome and not self.instance.usuario_id and not senha:
            self.add_error("senha", "Defina uma senha para o novo acesso.")
        if senha and not nome:
            self.add_error("username", "Informe o usuário para esta senha.")
        if senha:
            try:
                validate_password(senha)
            except forms.ValidationError as erro:
                self.add_error("senha", erro)
        return dados

    def save(self, commit=True):
        funcionario = super().save(commit=False)
        nome, senha = self.cleaned_data.get("username"), self.cleaned_data.get("senha")
        usuario = funcionario.usuario
        if nome:
            if usuario is None:
                usuario = Usuario(username=nome)
            usuario.username = nome
            usuario.email = funcionario.email
            usuario.first_name = funcionario.nome.split(" ")[0][:150]
            usuario.is_active = funcionario.ativo
            if senha:
                usuario.set_password(senha)
            usuario.save()
            funcionario.usuario = usuario
        funcionario.save()
        return funcionario


class HistoricoCargoForm(ModeloForm):
    class Meta:
        model = HistoricoCargo
        fields = ["cargo", "data_inicio", "data_fim"]

    def clean(self):
        dados = super().clean()
        inicio, fim = dados.get("data_inicio"), dados.get("data_fim")
        if inicio and fim and fim < inicio:
            self.add_error("data_fim", "O término não pode ser anterior ao início.")
        return dados


class HistoricoCargoBaseFormSet(BaseInlineFormSet):
    def clean(self):
        super().clean()
        periodos = {}
        for form in self.forms:
            dados = getattr(form, "cleaned_data", None)
            if not dados or dados.get("DELETE") or not dados.get("cargo") or not dados.get("data_inicio"):
                continue
            periodos.setdefault(dados["cargo"], []).append((dados["data_inicio"], dados.get("data_fim")))
        for cargo, lista in periodos.items():
            lista.sort(key=lambda p: p[0])
            for (_, fim_anterior), (inicio, _) in zip(lista, lista[1:]):
                if fim_anterior is None or fim_anterior >= inicio:
                    raise forms.ValidationError(f"Há períodos sobrepostos no cargo {cargo}.")


HistoricoCargoFormSet = inlineformset_factory(
    Funcionario, HistoricoCargo, form=HistoricoCargoForm, formset=HistoricoCargoBaseFormSet,
    extra=0, min_num=1, validate_min=True, can_delete=True,
)
