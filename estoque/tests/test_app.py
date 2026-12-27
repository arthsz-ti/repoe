from datetime import timedelta
from decimal import Decimal

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from estoque import servicos
from estoque.models import Categoria, Entrega, Fornecedor, Movimento, Produto
from estoque.reposicao import Situacao

pytestmark = pytest.mark.django_db


@pytest.fixture
def usuario():
    return get_user_model().objects.create_user("ana", password="senha-forte-123")


@pytest.fixture
def cliente(client, usuario):
    client.force_login(usuario)
    return client


@pytest.fixture
def api(usuario):
    c = APIClient()
    c.force_authenticate(usuario)
    return c


@pytest.fixture
def leite():
    f = Fornecedor.objects.create(nome="Laticínios Teste", prazo_entrega_dias=3)
    c = Categoria.objects.create(nome="Laticínios")
    p = Produto.objects.create(
        sku="LAT-1",
        nome="Leite",
        categoria=c,
        fornecedor=f,
        custo=Decimal("4"),
        preco=Decimal("6"),
        lote_minimo=Decimal("12"),
    )
    agora = timezone.now()
    Movimento.registrar(p, "E", 1000, data=agora - timedelta(days=40))
    for d in range(1, 29):
        Movimento.registrar(p, "S", 10, data=agora - timedelta(days=d))
    return p


def test_saldo_acompanha_movimentos(leite):
    assert leite.saldo == Decimal("720")
    Movimento.registrar(leite, "P", 5)
    assert leite.saldo == Decimal("715")
    Movimento.registrar(leite, "A", 700)  # inventário contou 700
    assert leite.saldo == Decimal("700")
    Movimento.registrar(leite, "E", 12)
    assert leite.saldo == Decimal("712")


def test_serie_de_vendas_preenche_dias_sem_venda(leite):
    serie = servicos.series_de_vendas([leite], dias=35)[leite.pk]
    assert len(serie) == 35
    assert serie.count(0.0) == 7
    assert sum(serie) == 280


def test_analise_do_produto(leite):
    item = servicos.analisar_produto(leite)
    assert item.analise.previsao.demanda_dia == pytest.approx(10, rel=0.05)
    assert item.analise.situacao is Situacao.EXCESSO  # 720 un ≈ 72 dias


def test_lista_de_compra_agrupa_por_fornecedor(leite):
    Movimento.registrar(leite, "A", 15)
    grupos = servicos.lista_de_compra(servicos.analisar_produtos())
    grupo = grupos[leite.fornecedor]
    assert grupo["itens"][0].analise.sugestao_compra % 12 == 0
    assert grupo["total"] == grupo["itens"][0].custo_sugestao


def test_telas_exigem_login(client):
    resposta = client.get(reverse("painel"))
    assert resposta.status_code == 302
    assert reverse("login") in resposta.url


@pytest.mark.parametrize("nome", ["painel", "produtos", "compras", "etiquetas"])
def test_telas_abrem(cliente, leite, nome):
    assert cliente.get(reverse(nome)).status_code == 200


def test_busca_htmx_devolve_so_a_tabela(cliente, leite):
    r = cliente.get(reverse("produtos"), {"q": "leite"}, HTTP_HX_REQUEST="true")
    html = r.content.decode()
    assert "Leite" in html and "<html" not in html


def test_registrar_movimento_pela_tela(cliente, leite):
    url = reverse("registrar_movimento", args=[leite.sku])
    r = cliente.post(
        url, {"tipo": "E", "quantidade": "24", "observacao": "pedido 1"}, HTTP_HX_REQUEST="true"
    )
    assert r.status_code == 200
    leite.refresh_from_db()
    assert leite.saldo == Decimal("744")


def test_quantidade_invalida_nao_grava(cliente, leite):
    url = reverse("registrar_movimento", args=[leite.sku])
    cliente.post(url, {"tipo": "S", "quantidade": "-3"}, HTTP_HX_REQUEST="true")
    leite.refresh_from_db()
    assert leite.saldo == Decimal("720")


def test_csv_da_lista_de_compra(cliente, leite):
    Movimento.registrar(leite, "A", 15)
    r = cliente.get(reverse("compras_csv"))
    texto = r.content.decode("utf-8-sig")
    assert r["Content-Type"].startswith("text/csv")
    assert "LAT-1;Leite" in texto


def test_api_reposicao(api, leite):
    r = api.get(f"/api/produtos/{leite.sku}/reposicao/")
    assert r.status_code == 200
    assert r.json()["situacao"] == "excesso"


def test_api_cria_movimento_e_atualiza_saldo(api, leite):
    r = api.post("/api/movimentos/", {"sku": "LAT-1", "tipo": "S", "quantidade": "20"})
    assert r.status_code == 201, r.content
    leite.refresh_from_db()
    assert leite.saldo == Decimal("700")


def test_api_recusa_quantidade_negativa(api, leite):
    r = api.post("/api/movimentos/", {"sku": "LAT-1", "tipo": "S", "quantidade": "-1"})
    assert r.status_code == 400


def test_api_entregas_filtra_por_data(api):
    hoje = timezone.localdate()
    for dia in (hoje, hoje, hoje + timedelta(days=1)):
        Entrega.objects.create(
            cliente="X", endereco="Rua A, 1", latitude=-23.18, longitude=-46.89, data=dia
        )
    r = api.get("/api/entregas/", {"data": hoje.isoformat()})
    assert r.status_code == 200
    assert len(r.json()) == 2
    assert isinstance(r.json()[0]["latitude"], float)
    assert api.get("/api/entregas/", {"data": "ontem"}).status_code == 400


def test_api_exige_autenticacao(client):
    assert client.get("/api/produtos/").status_code in (401, 403)


def test_carregar_demo_cria_todas_as_situacoes():
    call_command("carregar_demo", "--dias", "56", verbosity=0)
    situacoes = {i.analise.situacao for i in servicos.analisar_produtos()}
    assert {Situacao.RUPTURA, Situacao.CRITICO, Situacao.REPOR, Situacao.OK} <= situacoes
    assert Entrega.objects.filter(data=timezone.localdate()).count() >= 14
    assert get_user_model().objects.filter(username="demo").exists()


def test_calculadora_sugere_e_so_grava_no_post(cliente, leite):
    url = reverse("preco", args=[leite.sku])
    taxas = {"custo": "42", "imposto": "8", "cartao": "3", "despesa": "15", "lucro": "14"}
    r = cliente.get(url, taxas)
    assert r.context["sugerido"].preco == Decimal("70.00")
    leite.refresh_from_db()
    assert leite.preco == Decimal("6")
    cliente.post(url, {"custo": "42", "preco": "69.90"})
    leite.refresh_from_db()
    assert (leite.custo, leite.preco) == (Decimal("42"), Decimal("69.90"))
    # as taxas da loja seguem para o próximo produto
    assert cliente.get(url).context["form"]["despesa"].value() == "15"


def test_calculadora_com_conta_impossivel_avisa(cliente, leite):
    r = cliente.get(
        reverse("preco", args=[leite.sku]),
        {"custo": "10", "imposto": "50", "cartao": "10", "despesa": "30", "lucro": "10"},
    )
    assert "sugerido" not in r.context
    assert "100% ou mais" in r.content.decode()


def test_preco_negativo_nao_grava(cliente, leite):
    cliente.post(reverse("preco", args=[leite.sku]), {"custo": "4", "preco": "-1"})
    leite.refresh_from_db()
    assert leite.preco == Decimal("6")


def test_folha_de_etiquetas_respeita_quantidade_e_limite(cliente, leite):
    url = reverse("imprimir_etiquetas")
    r = cliente.get(url, {f"qtd-{leite.sku}": "3"})
    assert r.content.decode().count('class="etiqueta"') == 3
    r = cliente.get(url, {f"qtd-{leite.sku}": "999999999"})
    assert len(r.context["etiquetas"]) == 500
    assert cliente.get(url).status_code == 302


def test_pedido_pronto_nao_revela_custo(cliente, leite):
    Movimento.registrar(leite, "A", 15)
    grupo = servicos.lista_de_compra(servicos.analisar_produtos())[leite.fornecedor]
    assert "un de Leite" in grupo["mensagem"]
    assert "R$" not in grupo["mensagem"]
    assert "wa.me/?text=Ol%C3%A1" in cliente.get(reverse("compras")).content.decode()


@pytest.mark.parametrize("nome", ["etiquetas", "imprimir_etiquetas"])
def test_etiquetas_exigem_login(client, nome):
    assert reverse("login") in client.get(reverse(nome)).url
