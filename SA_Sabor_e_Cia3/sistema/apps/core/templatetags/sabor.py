from django import template

from apps.core.utils import formatar_brl, formatar_quantidade

register = template.Library()

TONS_STATUS = {
    "recebido": "info", "em_preparo": "amber", "pronto": "green", "saiu_entrega": "violet",
    "concluido": "neutral", "cancelado": "red",
    "aguardando": "red", "atribuida": "info", "em_rota": "violet", "entregue": "green", "cancelada": "neutral",
    "Pago": "green", "Parcial": "amber", "Pendente": "red", "Estornado": "neutral", "Cancelado": "neutral",
    "Vigente": "green", "Agendada": "info", "Agendado": "info", "Encerrada": "neutral",
    "Expirado": "neutral", "Inativo": "neutral",
}


@register.filter
def brl(valor):
    return formatar_brl(valor)


@register.filter
def qtd(valor):
    return formatar_quantidade(valor)


@register.filter
def tom(valor):
    return TONS_STATUS.get(str(valor), "neutral")


@register.filter
def estrelas(nota):
    nota = int(nota or 0)
    return "★" * nota + "☆" * (5 - nota)


@register.filter
def rotulo_campo(formset, nome):
    return formset.form.base_fields[nome].label
