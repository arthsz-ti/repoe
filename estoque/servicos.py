"""Ponte entre o banco de dados e o motor de reposição."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from django.conf import settings
from django.db.models import Sum
from django.db.models.functions import TruncDate
from django.utils import timezone

from . import reposicao
from .models import Movimento, Produto


@dataclass
class Item:
    produto: Produto
    analise: reposicao.Analise
    vendas: list[float]

    @property
    def custo_sugestao(self) -> Decimal:
        return (self.analise.sugestao_compra * self.produto.custo).quantize(Decimal("0.01"))


def _parametros() -> dict:
    return settings.REPOE


def series_de_vendas(produtos, dias: int | None = None, hoje: date | None = None):
    """Vendas diárias (saídas) de cada produto, com zero nos dias sem venda."""
    dias = dias or _parametros()["JANELA_HISTORICO_DIAS"]
    hoje = hoje or timezone.localdate()
    inicio = hoje - timedelta(days=dias)
    linhas = (
        Movimento.objects.filter(
            produto__in=produtos,
            tipo=Movimento.Tipo.SAIDA,
            data__date__gte=inicio,
            data__date__lt=hoje,
        )
        .annotate(dia=TruncDate("data"))
        .values("produto_id", "dia")
        .annotate(total=Sum("quantidade"))
    )
    por_produto: dict[int, dict[date, float]] = defaultdict(dict)
    for linha in linhas:
        por_produto[linha["produto_id"]][linha["dia"]] = float(linha["total"])
    calendario = [inicio + timedelta(days=i) for i in range(dias)]
    return {p.pk: [por_produto[p.pk].get(d, 0.0) for d in calendario] for p in produtos}


def analisar_produtos(produtos=None, hoje: date | None = None) -> list[Item]:
    params = _parametros()
    produtos = list(
        (produtos if produtos is not None else Produto.objects.filter(ativo=True)).select_related(
            "fornecedor", "categoria"
        )
    )
    series = series_de_vendas(produtos, hoje=hoje)
    itens = []
    for p in produtos:
        analise = reposicao.analisar(
            saldo=float(p.saldo),
            vendas_diarias=series[p.pk],
            prazo_dias=p.fornecedor.prazo_entrega_dias,
            lote_minimo=p.lote_minimo,
            nivel_servico=params["NIVEL_SERVICO"],
            ciclo_dias=params["CICLO_COMPRA_DIAS"],
        )
        itens.append(Item(p, analise, series[p.pk]))
    itens.sort(key=lambda i: (i.analise.situacao.prioridade, i.analise.cobertura_dias or 0))
    return itens


def analisar_produto(produto: Produto) -> Item:
    return analisar_produtos(Produto.objects.filter(pk=produto.pk))[0]


def lista_de_compra(itens: list[Item]) -> dict:
    """Sugestões agrupadas por fornecedor, do mais urgente para o menos."""
    grupos: dict = defaultdict(list)
    for item in itens:
        if item.analise.sugestao_compra > 0:
            grupos[item.produto.fornecedor].append(item)
    return {
        fornecedor: {
            "itens": lista,
            "total": sum((i.custo_sugestao for i in lista), Decimal("0")),
            "mensagem": mensagem_pedido(lista),
        }
        for fornecedor, lista in sorted(grupos.items(), key=lambda kv: kv[0].nome)
    }


def _numero(valor: Decimal) -> str:
    return f"{valor.normalize():f}".replace(".", ",")


def mensagem_pedido(itens: list[Item]) -> str:
    """Texto do pedido, pronto para mandar ao fornecedor. Não leva custo nem saldo."""
    linhas = [
        f"• {_numero(i.analise.sugestao_compra)} {i.produto.unidade} de {i.produto.nome}"
        for i in itens
    ]
    return "\n".join(
        ["Olá! Gostaria de fazer este pedido:", "", *linhas, "", "Pode confirmar preço e entrega?"]
    )
