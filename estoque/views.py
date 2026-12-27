import csv
from decimal import Decimal

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import F, Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from . import precos, servicos
from .forms import CalculoPrecoForm, MovimentoForm, PrecoForm
from .models import Movimento, Produto
from .reposicao import Situacao


def _eh_htmx(request) -> bool:
    return request.headers.get("HX-Request") == "true"


@login_required
def painel(request):
    itens = servicos.analisar_produtos()
    contagem = {s: 0 for s in Situacao}
    for item in itens:
        contagem[item.analise.situacao] += 1
    compra = servicos.lista_de_compra(itens)
    valor_estoque = Produto.objects.filter(ativo=True).aggregate(
        total=Sum(F("saldo") * F("custo"))
    )["total"] or Decimal("0")
    urgentes = [
        i
        for i in itens
        if i.analise.situacao in (Situacao.RUPTURA, Situacao.CRITICO, Situacao.REPOR)
    ]
    return render(
        request,
        "estoque/painel.html",
        {
            "contagem": contagem,
            "total_produtos": len(itens),
            "valor_estoque": valor_estoque,
            "custo_compra": sum((g["total"] for g in compra.values()), Decimal("0")),
            "fornecedores_compra": len(compra),
            "urgentes": urgentes[:10],
            "excesso": [i for i in itens if i.analise.situacao == Situacao.EXCESSO][:5],
            "movimentos": Movimento.objects.select_related("produto")[:8],
        },
    )


@login_required
def produtos(request):
    busca = request.GET.get("q", "").strip()
    filtro = request.GET.get("situacao", "")
    qs = Produto.objects.filter(ativo=True)
    if busca:
        qs = qs.filter(
            Q(nome__icontains=busca) | Q(sku__icontains=busca) | Q(categoria__nome__icontains=busca)
        )
    itens = servicos.analisar_produtos(qs)
    if filtro:
        itens = [i for i in itens if i.analise.situacao.value == filtro]
    contexto = {"itens": itens, "busca": busca, "filtro": filtro, "situacoes": list(Situacao)}
    if _eh_htmx(request):
        return render(request, "estoque/parciais/tabela_produtos.html", contexto)
    return render(request, "estoque/produtos.html", contexto)


@login_required
def produto(request, sku):
    p = get_object_or_404(Produto.objects.select_related("fornecedor", "categoria"), sku=sku)
    return render(
        request,
        "estoque/produto.html",
        {
            "item": servicos.analisar_produto(p),
            "form": MovimentoForm(),
            "movimentos": p.movimentos.all()[:15],
        },
    )


@login_required
@require_POST
def registrar_movimento(request, sku):
    p = get_object_or_404(Produto, sku=sku)
    form = MovimentoForm(request.POST)
    if form.is_valid():
        Movimento.registrar(
            p,
            form.cleaned_data["tipo"],
            form.cleaned_data["quantidade"],
            observacao=form.cleaned_data["observacao"],
        )
        messages.success(request, "Movimento registrado.")
        form = MovimentoForm()
    contexto = {
        "item": servicos.analisar_produto(p),
        "form": form,
        "movimentos": p.movimentos.all()[:15],
    }
    if _eh_htmx(request):
        return render(request, "estoque/parciais/produto_corpo.html", contexto)
    return redirect("produto", sku=sku)


@login_required
def compras(request):
    grupos = servicos.lista_de_compra(servicos.analisar_produtos())
    return render(
        request,
        "estoque/compras.html",
        {
            "grupos": grupos,
            "total": sum((g["total"] for g in grupos.values()), Decimal("0")),
            "hoje": timezone.localdate(),
        },
    )


@login_required
def compras_csv(request):
    grupos = servicos.lista_de_compra(servicos.analisar_produtos())
    resposta = HttpResponse(content_type="text/csv; charset=utf-8")
    resposta["Content-Disposition"] = (
        f'attachment; filename="lista-de-compra-{timezone.localdate():%Y-%m-%d}.csv"'
    )
    resposta.write("﻿")  # BOM: o Excel abre os acentos corretamente
    escritor = csv.writer(resposta, delimiter=";")
    escritor.writerow(
        [
            "Fornecedor",
            "SKU",
            "Produto",
            "Saldo",
            "Comprar",
            "Unidade",
            "Custo unitário",
            "Custo total",
            "Situação",
        ]
    )
    for fornecedor, grupo in grupos.items():
        for i in grupo["itens"]:
            escritor.writerow(
                [
                    fornecedor.nome,
                    i.produto.sku,
                    i.produto.nome,
                    str(i.produto.saldo).replace(".", ","),
                    str(i.analise.sugestao_compra).replace(".", ","),
                    i.produto.unidade,
                    str(i.produto.custo).replace(".", ","),
                    str(i.custo_sugestao).replace(".", ","),
                    i.analise.situacao.rotulo,
                ]
            )
    return resposta


TAXAS = ["imposto", "cartao", "despesa", "lucro"]


@login_required
def preco(request, sku):
    """Calculadora de preço. GET calcula, POST grava o custo e o preço escolhidos."""
    p = get_object_or_404(Produto, sku=sku)
    if request.method == "POST":
        form = PrecoForm(request.POST, instance=p)
        if form.is_valid():
            form.save()
            messages.success(request, "Preço salvo. Já pode imprimir a etiqueta.")
        else:
            messages.error(request, "Não salvei: confira o custo e o preço.")
        return redirect("preco", sku=sku)

    # As taxas são da loja, não do produto: ficam na sessão para o próximo cálculo.
    iniciais = {**settings.REPOE_TAXAS, **request.session.get("taxas", {}), "custo": p.custo}
    calculando = "custo" in request.GET
    form = CalculoPrecoForm(request.GET if calculando else iniciais)
    contexto = {"produto": p, "form": form}
    if form.is_valid():
        d = form.cleaned_data
        taxas = precos.Taxas(d["imposto"], d["cartao"], d["despesa"])
        contexto["atual"] = precos.compor(p.preco, d["custo"], taxas) if p.preco else None
        try:
            sugerido = precos.sugerir(d["custo"], taxas, d["lucro"])
        except ValueError as erro:
            form.add_error(None, str(erro))
        else:
            contexto["sugerido"] = precos.compor(sugerido, d["custo"], taxas)
            if calculando:
                request.session["taxas"] = {nome: str(d[nome]) for nome in TAXAS}
    return render(request, "estoque/preco.html", contexto)


MAXIMO_ETIQUETAS = 500


@login_required
def etiquetas(request):
    return render(
        request,
        "estoque/etiquetas.html",
        {
            "produtos": Produto.objects.filter(ativo=True, preco__gt=0).select_related("categoria"),
            "marcado": request.GET.get("sku", ""),
            "maximo": MAXIMO_ETIQUETAS,
        },
    )


@login_required
def imprimir_etiquetas(request):
    """Folha A4 com as etiquetas. A quantidade de cada produto vem em ?qtd-<sku>=N."""
    lista = []
    for p in Produto.objects.filter(ativo=True, preco__gt=0):
        texto = request.GET.get(f"qtd-{p.sku}", "")
        if texto.isdecimal():
            # corta aqui: um número absurdo na URL não pode montar uma página gigante
            lista += [p] * min(int(texto[:4]), MAXIMO_ETIQUETAS - len(lista))
    if not lista:
        messages.error(request, "Escolha a quantidade de pelo menos um produto.")
        return redirect("etiquetas")
    return render(request, "estoque/imprimir_etiquetas.html", {"etiquetas": lista})
