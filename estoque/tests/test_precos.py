from decimal import Decimal

import pytest

from estoque import precos
from estoque.templatetags.repoe import codigo_de_barras

D = Decimal
TAXAS = precos.Taxas(imposto=D("8"), cartao=D("3"), despesa=D("15"))


def test_preco_divide_o_custo_pelo_que_sobra():
    assert precos.sugerir(D("42"), TAXAS, D("14")) == D("70.00")


def test_lucro_nunca_fica_abaixo_do_pedido():
    for centavos in range(100, 5000, 37):
        custo = D(centavos) / 100
        preco = precos.sugerir(custo, TAXAS, D("14"))
        # um centavo de folga por taxa arredondada
        assert precos.compor(preco, custo, TAXAS).lucro >= preco * D("0.14") - D("0.03")


def test_taxas_que_somam_cem_nao_tem_preco():
    with pytest.raises(ValueError):
        precos.sugerir(D("10"), TAXAS, D("74"))


def test_fatias_somam_o_preco_mesmo_com_prejuizo():
    c = precos.compor(D("12.90"), D("11.37"), TAXAS)
    assert sum(f.valor for f in c.fatias) == c.preco
    assert c.lucro < 0


def test_codigo_de_barras_code128():
    # 7 caracteres: início B + 7 + verificador = 9 símbolos de 11 módulos, mais 13 do fim
    svg = codigo_de_barras("LAT-001")
    assert f'viewBox="-10 0 {9 * 11 + 13 + 20} 30"' in svg
    assert svg.count("<rect") == 9 * 3 + 4
    assert codigo_de_barras("maçã") == ""
