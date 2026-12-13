"""Testes do motor de reposição (sem banco de dados)."""

from decimal import Decimal

import pytest

from estoque.reposicao import Situacao, analisar, arredondar_lote, prever, z_do_nivel_de_servico


def test_demanda_constante_e_prevista_sem_erro():
    p = prever([10.0] * 30)
    assert p.demanda_dia == pytest.approx(10)
    assert p.tendencia_dia == pytest.approx(0)
    assert p.desvio == pytest.approx(0)


def test_holt_capta_tendencia_de_alta():
    serie = [10 + 0.5 * d for d in range(40)]
    p = prever(serie)
    assert p.tendencia_dia > 0.3
    assert p.demanda_dia > 25  # acompanha o fim da série, não a média (~19,75)


def test_previsao_para_n_dias_soma_a_tendencia():
    p = prever([5.0] * 10)
    assert p.para(3) == pytest.approx(15)


def test_serie_vazia_ou_curta():
    assert prever([]).demanda_dia == 0
    assert prever([4]).demanda_dia == 4


def test_z_do_nivel_de_servico():
    assert z_do_nivel_de_servico(0.95) == pytest.approx(1.645, abs=1e-3)
    with pytest.raises(ValueError):
        z_do_nivel_de_servico(1.2)


@pytest.mark.parametrize(
    "qtd,lote,esperado",
    [
        (0, Decimal("12"), Decimal("0")),
        (1, Decimal("12"), Decimal("12")),
        (12, Decimal("12"), Decimal("12")),
        (12.01, Decimal("12"), Decimal("24")),
        (2.3, Decimal("0.5"), Decimal("2.5")),
        (7, Decimal("0"), Decimal("7")),
    ],
)
def test_arredondamento_para_o_lote(qtd, lote, esperado):
    assert arredondar_lote(qtd, lote) == esperado


def test_resultado_sem_notacao_cientifica():
    assert str(arredondar_lote(175, Decimal("12"))) == "180"


def test_ponto_de_pedido_com_demanda_estavel():
    a = analisar(saldo=100, vendas_diarias=[10.0] * 30, prazo_dias=3, ciclo_dias=7)
    assert a.estoque_seguranca == pytest.approx(0)
    assert a.ponto_pedido == pytest.approx(30)
    assert a.estoque_maximo == pytest.approx(100)
    assert a.cobertura_dias == pytest.approx(10)
    assert a.situacao is Situacao.OK
    assert a.sugestao_compra == 0


@pytest.mark.parametrize(
    "saldo,situacao",
    [
        (0, Situacao.RUPTURA),
        (20, Situacao.CRITICO),  # acaba em 2 dias, fornecedor leva 3
        (30, Situacao.REPOR),  # exatamente no ponto de pedido
        (60, Situacao.OK),
        (1000, Situacao.EXCESSO),
    ],
)
def test_situacoes(saldo, situacao):
    a = analisar(saldo=saldo, vendas_diarias=[10.0] * 30, prazo_dias=3)
    assert a.situacao is situacao


def test_sugestao_volta_ao_estoque_maximo_em_lotes():
    a = analisar(
        saldo=25, vendas_diarias=[10.0] * 30, prazo_dias=3, ciclo_dias=7, lote_minimo=Decimal("12")
    )
    # máximo 100 − saldo 25 = 75 → 7 lotes de 12
    assert a.sugestao_compra == Decimal("84")


def test_variabilidade_aumenta_estoque_de_seguranca():
    estavel = analisar(50, [10.0] * 42, prazo_dias=4)
    instavel = analisar(50, [2.0, 18.0] * 21, prazo_dias=4)
    assert instavel.estoque_seguranca > estavel.estoque_seguranca > -1e-9


def test_produto_sem_vendas_nao_gera_compra():
    a = analisar(saldo=10, vendas_diarias=[0.0] * 30, prazo_dias=3)
    assert a.situacao is Situacao.SEM_GIRO
    assert a.sugestao_compra == 0
