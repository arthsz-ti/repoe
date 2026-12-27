"""Formação de preço: do custo ao preço de venda, em funções puras.

Imposto, taxa do cartão, despesa e lucro são porcentagens do **preço de venda**, não do
custo. Por isso o custo é dividido pelo que sobra do preço, e não multiplicado:

    preço = custo ÷ (1 − (imposto + cartão + despesa + lucro))

Somar 40% em cima de um custo de R$ 42,00 daria R$ 58,80, e as mesmas taxas comeriam o
lucro. Dividindo por 0,60, o preço certo é R$ 70,00.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal

CENTAVO = Decimal("0.01")
CEM = Decimal("100")


@dataclass(frozen=True)
class Taxas:
    """Porcentagens sobre o preço de venda."""

    imposto: Decimal
    cartao: Decimal
    despesa: Decimal

    @property
    def total(self) -> Decimal:
        return self.imposto + self.cartao + self.despesa


@dataclass(frozen=True)
class Fatia:
    chave: str
    rotulo: str
    valor: Decimal
    porcento: Decimal
    inicio: Decimal  # onde a fatia começa na barra, em %


@dataclass(frozen=True)
class Composicao:
    """Para onde vai cada real de uma venda."""

    preco: Decimal
    fatias: list[Fatia]
    lucro: Decimal
    margem: Decimal


def _centavos(valor: Decimal) -> Decimal:
    return valor.quantize(CENTAVO, ROUND_HALF_UP)


def sugerir(custo: Decimal, taxas: Taxas, lucro: Decimal) -> Decimal:
    """Menor preço, em centavos, que paga tudo e ainda deixa o lucro desejado."""
    sobra = 1 - (taxas.total + lucro) / CEM
    if sobra <= 0:
        raise ValueError("Taxas e lucro somam 100% ou mais: nenhum preço paga essa conta.")
    return (custo / sobra).quantize(CENTAVO, ROUND_CEILING)


def compor(preco: Decimal, custo: Decimal, taxas: Taxas) -> Composicao:
    """Divide um preço em custo, taxas e o que sobra. O lucro pode ser negativo."""
    partes = [
        ("custo", "Custo", custo),
        ("imposto", "Imposto", _centavos(preco * taxas.imposto / CEM)),
        ("cartao", "Cartão", _centavos(preco * taxas.cartao / CEM)),
        ("despesa", "Despesa", _centavos(preco * taxas.despesa / CEM)),
    ]
    lucro = preco - sum((valor for _, _, valor in partes), Decimal("0"))
    partes.append(("lucro", "Lucro", lucro))
    fatias, inicio = [], Decimal("0")
    for chave, rotulo, valor in partes:
        porcento = (valor / preco * CEM).quantize(CENTAVO)
        fatias.append(Fatia(chave, rotulo, valor, porcento, inicio))
        inicio += porcento
    return Composicao(preco, fatias, lucro, fatias[-1].porcento)
