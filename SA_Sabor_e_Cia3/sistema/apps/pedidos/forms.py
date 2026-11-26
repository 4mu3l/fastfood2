from apps.core.forms import ModeloForm

from .models import Mesa


class MesaForm(ModeloForm):
    class Meta:
        model = Mesa
        fields = ["numero", "capacidade", "ativa"]
