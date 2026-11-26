from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django.core.validators import RegexValidator

CENTAVO = Decimal("0.01")

validar_telefone = RegexValidator(
    r"^\(?\d{2}\)?\s?9?\d{4}-?\d{4}$", "Informe um telefone válido, como (47) 99999-0000."
)
validar_cep = RegexValidator(r"^\d{5}-?\d{3}$", "Informe um CEP válido, como 89200-000.")


def dinheiro(valor) -> Decimal:
    return Decimal(valor).quantize(CENTAVO, rounding=ROUND_HALF_UP)


def decimal_ou_none(valor):
    if valor in (None, ""):
        return None
    try:
        return Decimal(str(valor).replace(",", "."))
    except (InvalidOperation, ValueError):
        return None


def formatar_brl(valor) -> str:
    if valor is None or valor == "":
        return "—"
    texto = f"{dinheiro(valor):,.2f}"
    return "R$ " + texto.replace(",", "X").replace(".", ",").replace("X", ".")


def formatar_quantidade(valor) -> str:
    if valor is None:
        return "—"
    texto = f"{Decimal(valor):,.3f}".rstrip("0").rstrip(".")
    return texto.replace(",", "X").replace(".", ",").replace("X", ".")


def validar_cpf(valor: str) -> None:
    from django.core.exceptions import ValidationError

    digitos = [int(c) for c in valor if c.isdigit()]
    invalido = ValidationError("Informe um CPF válido.")
    if len(digitos) != 11 or len(set(digitos)) == 1:
        raise invalido
    for tamanho in (9, 10):
        soma = sum(d * (tamanho + 1 - i) for i, d in enumerate(digitos[:tamanho]))
        if (soma * 10 % 11) % 10 != digitos[tamanho]:
            raise invalido
