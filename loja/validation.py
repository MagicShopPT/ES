import re

MAX_DATABASE_ID = 2**63 - 1


class ValidationError(ValueError):
    def __init__(self, message, field=None):
        super().__init__(message)
        self.field = field


def required_text(value, label, field, maximum):
    value = value.strip()
    if not value or len(value) > maximum:
        raise ValidationError(f"Indique {label} com 1 a {maximum} caracteres.", field)
    return value


def description_text(value):
    value = value.strip()
    if len(value) > 2000:
        raise ValidationError("A descrição pode ter até 2000 caracteres.", "descricao")
    return value


def whole_number(value, field, minimum=0, maximum=1_000_000_000):
    max_digits = max(10, len(str(maximum)))
    if type(value) is int:
        number = value
    elif isinstance(value, str) and re.fullmatch(rf"[0-9]{{1,{max_digits}}}", value.strip()):
        number = int(value)
    else:
        number = -1
    if not minimum <= number <= maximum:
        raise ValidationError(f"Indique um número inteiro entre {minimum} e {maximum}.", field)
    return number


def price_cents(value):
    match = re.fullmatch(r"([0-9]{1,6})(?:[,.]([0-9]{1,2}))?", str(value).strip())
    if match is None:
        raise ValidationError("Indique um preço entre 0,00 € e 999 999,99 €, com até duas casas decimais.", "preco")
    euros, fractional = match.groups()
    return int(euros) * 100 + int((fractional or "").ljust(2, "0"))
