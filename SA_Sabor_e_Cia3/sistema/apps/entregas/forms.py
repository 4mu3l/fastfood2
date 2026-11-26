from django import forms

from apps.core import perfis
from apps.core.forms import ModeloForm
from apps.funcionarios.models import Funcionario

from .models import Entregador, FaixaTaxaEntrega


class EntregadorForm(ModeloForm):
    class Meta:
        model = Entregador
        fields = ["funcionario", "veiculo", "placa", "ativo"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["funcionario"].queryset = Funcionario.objects.com_perfil_ativo(perfis.ENTREGADOR)
        self.fields["funcionario"].help_text = "Somente funcionários com cargo vigente de entregador."

    def clean(self):
        dados = super().clean()
        if dados.get("veiculo") in ("moto", "carro") and not dados.get("placa"):
            self.add_error("placa", "Informe a placa do veículo.")
        return dados


class FaixaForm(ModeloForm):
    class Meta:
        model = FaixaTaxaEntrega
        fields = ["distancia_maxima_km", "valor"]


class DefinirEntregadorForm(forms.Form):
    entregador = forms.ModelChoiceField(queryset=Entregador.objects.all())
