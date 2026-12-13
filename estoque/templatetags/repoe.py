"""Filtros e tags de apresentação (moeda, números e mini-gráfico SVG)."""

from decimal import Decimal

from django import template
from django.utils.safestring import mark_safe

register = template.Library()


@register.filter
def brl(valor) -> str:
    if valor is None or valor == "":
        return "–"
    texto = f"{Decimal(valor):,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {texto}"


@register.filter
def qtd(valor) -> str:
    if valor is None:
        return "–"
    numero = float(valor)
    texto = f"{numero:,.0f}" if numero == int(numero) else f"{numero:,.1f}"
    return texto.replace(",", "X").replace(".", ",").replace("X", ".")


@register.filter
def dias(valor) -> str:
    if valor is None:
        return "–"
    if valor > 365:
        return "> 1 ano"
    return f"{valor:.0f} d" if valor >= 1 else "< 1 d"


@register.simple_tag
def minigrafico(serie, largura=220, altura=44, referencia=None):
    """Barras das vendas diárias, com linha opcional de referência (ex.: demanda prevista)."""
    if not serie:
        return ""
    maximo = max(max(serie), referencia or 0, 1e-9)
    n = len(serie)
    passo = largura / n
    barras = []
    for i, v in enumerate(serie):
        h = (v / maximo) * (altura - 2)
        barras.append(
            f'<rect x="{i * passo:.2f}" y="{altura - h:.2f}" width="{max(passo - 1, 1):.2f}" '
            f'height="{h:.2f}" rx="1"/>'
        )
    linha = ""
    if referencia:
        y = altura - (referencia / maximo) * (altura - 2)
        linha = (
            f'<line x1="0" x2="{largura}" y1="{y:.2f}" y2="{y:.2f}" '
            f'class="ref" stroke-dasharray="4 3"/>'
        )
    svg = (
        f'<svg class="mini" viewBox="0 0 {largura} {altura}" width="{largura}" height="{altura}" '
        f'role="img" aria-label="vendas diárias">{"".join(barras)}{linha}</svg>'
    )
    return mark_safe(svg)
