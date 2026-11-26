from django import forms
from django.contrib.auth.forms import AuthenticationForm

FORMATO_DATA_HORA = "%Y-%m-%dT%H:%M"


class EstiloFormMixin:
    """Padroniza widgets e classes de todos os formulários do sistema."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in self.fields.values():
            widget = campo.widget
            if isinstance(campo, forms.DateTimeField):
                campo.widget = widget = forms.DateTimeInput(
                    attrs={"type": "datetime-local"}, format=FORMATO_DATA_HORA
                )
                campo.input_formats = [FORMATO_DATA_HORA, "%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S"]
            elif isinstance(campo, forms.DateField):
                campo.widget = widget = forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")
                campo.input_formats = ["%Y-%m-%d", "%d/%m/%Y"]
            if isinstance(widget, forms.CheckboxInput):
                widget.attrs.setdefault("class", "check")
            elif isinstance(widget, forms.CheckboxSelectMultiple):
                continue
            elif isinstance(widget, forms.Select):
                widget.attrs.setdefault("class", "input select")
            elif isinstance(widget, forms.ClearableFileInput):
                widget.attrs.setdefault("class", "input file")
            else:
                widget.attrs.setdefault("class", "input")
            if isinstance(widget, forms.Textarea):
                widget.attrs.setdefault("rows", 3)


class ModeloForm(EstiloFormMixin, forms.ModelForm):
    pass


class LoginForm(EstiloFormMixin, AuthenticationForm):
    error_messages = {
        "invalid_login": "Usuário ou senha incorretos.",
        "inactive": "Este acesso está desativado.",
    }
