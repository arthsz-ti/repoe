"""Motor de reposição: previsão de demanda e quanto comprar.

Funções puras (sem banco de dados), para serem fáceis de testar e de explicar.

Ideia geral
-----------
1. A demanda diária é prevista com suavização exponencial de Holt (nível +
   tendência). Ela reage mais rápido que uma média simples quando o produto
   começa a vender mais ou menos.
2. O estoque de segurança cobre a incerteza durante o prazo do fornecedor:
   ``ES = z × σ × √prazo``, em que ``z`` vem do nível de serviço desejado
   (95% → z ≈ 1,64) e ``σ`` é o desvio dos erros de previsão.
3. Ponto de pedido: ``demanda × prazo + ES``. Abaixo dele, é hora de comprar.
4. Quanto comprar: o suficiente para voltar ao estoque máximo
   (``ponto de pedido + demanda × ciclo de compra``), arredondado para o
   lote mínimo do fornecedor.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import ROUND_CEILING, Decimal
from enum import StrEnum
from statistics import NormalDist


class Situacao(StrEnum):
    RUPTURA = "ruptura"
    CRITICO = "critico"
    REPOR = "repor"
    OK = "ok"
    EXCESSO = "excesso"
    SEM_GIRO = "sem_giro"

    @property
    def rotulo(self) -> str:
        return {
            "ruptura": "Em falta",
            "critico": "Crítico",
            "repor": "Repor",
            "ok": "OK",
            "excesso": "Excesso",
            "sem_giro": "Sem giro",
        }[self.value]

    @property
    def prioridade(self) -> int:
        ordem = ["ruptura", "critico", "repor", "excesso", "sem_giro", "ok"]
        return ordem.index(self.value)


@dataclass(frozen=True)
class Previsao:
    demanda_dia: float
    tendencia_dia: float
    desvio: float

    def para(self, dias: int) -> float:
        """Demanda total prevista para os próximos `dias`."""
        total = sum(max(self.demanda_dia + self.tendencia_dia * h, 0.0) for h in range(1, dias + 1))
        return total


@dataclass(frozen=True)
class Analise:
    previsao: Previsao
    estoque_seguranca: float
    ponto_pedido: float
    estoque_maximo: float
    cobertura_dias: float | None
    sugestao_compra: Decimal
    situacao: Situacao


def prever(vendas_diarias: list[float], alfa: float = 0.3, beta: float = 0.1) -> Previsao:
    """Suavização exponencial de Holt sobre a série diária (mais antiga → mais recente)."""
    serie = [float(v) for v in vendas_diarias]
    if not serie:
        return Previsao(0.0, 0.0, 0.0)
    if len(serie) == 1:
        return Previsao(serie[0], 0.0, 0.0)

    # inicialização: nível = média da primeira semana; tendência = 0
    inicio = serie[: min(7, len(serie))]
    nivel = sum(inicio) / len(inicio)
    tendencia = 0.0
    erros = []
    for valor in serie:
        previsto = nivel + tendencia
        erros.append(valor - previsto)
        novo_nivel = alfa * valor + (1 - alfa) * (nivel + tendencia)
        tendencia = beta * (novo_nivel - nivel) + (1 - beta) * tendencia
        nivel = novo_nivel

    # descarta a fase de aquecimento ao medir o erro
    uteis = erros[min(7, len(erros) - 1) :] or erros
    desvio = math.sqrt(sum(e * e for e in uteis) / len(uteis))
    return Previsao(max(nivel, 0.0), tendencia, desvio)


def z_do_nivel_de_servico(nivel: float) -> float:
    if not 0.5 <= nivel < 1:
        raise ValueError("nível de serviço deve estar entre 0,5 e 1 (ex.: 0.95)")
    return NormalDist().inv_cdf(nivel)


def arredondar_lote(quantidade: float, lote: Decimal) -> Decimal:
    if quantidade <= 0:
        return Decimal("0")
    lote = lote if lote > 0 else Decimal("1")
    lotes = (Decimal(str(quantidade)) / lote).to_integral_value(rounding=ROUND_CEILING)
    total = lotes * lote
    if total == total.to_integral_value():
        return total.quantize(Decimal("1"))
    return total.normalize()


def analisar(
    saldo: float,
    vendas_diarias: list[float],
    prazo_dias: int,
    lote_minimo: Decimal = Decimal("1"),
    nivel_servico: float = 0.95,
    ciclo_dias: int = 7,
) -> Analise:
    prev = prever(vendas_diarias)
    prazo = max(prazo_dias, 1)

    if prev.demanda_dia <= 1e-9 and prev.tendencia_dia <= 0:
        situacao = Situacao.RUPTURA if saldo <= 0 and any(vendas_diarias) else Situacao.SEM_GIRO
        return Analise(prev, 0.0, 0.0, 0.0, None, Decimal("0"), situacao)

    z = z_do_nivel_de_servico(nivel_servico)
    es = z * prev.desvio * math.sqrt(prazo)
    demanda_prazo = prev.para(prazo)
    ponto_pedido = demanda_prazo + es
    estoque_maximo = ponto_pedido + prev.para(prazo + ciclo_dias) - demanda_prazo
    cobertura = saldo / prev.demanda_dia if prev.demanda_dia > 0 else None

    if saldo <= 0:
        situacao = Situacao.RUPTURA
    elif saldo < demanda_prazo:
        situacao = Situacao.CRITICO  # acaba antes de o pedido chegar
    elif saldo <= ponto_pedido:
        situacao = Situacao.REPOR
    elif cobertura is not None and cobertura > max(4 * (prazo + ciclo_dias), 45):
        situacao = Situacao.EXCESSO
    else:
        situacao = Situacao.OK

    sugestao = Decimal("0")
    if situacao in (Situacao.RUPTURA, Situacao.CRITICO, Situacao.REPOR):
        sugestao = arredondar_lote(estoque_maximo - max(saldo, 0), lote_minimo)

    return Analise(
        previsao=prev,
        estoque_seguranca=es,
        ponto_pedido=ponto_pedido,
        estoque_maximo=estoque_maximo,
        cobertura_dias=cobertura,
        sugestao_compra=sugestao,
        situacao=situacao,
    )
