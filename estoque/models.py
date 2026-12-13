from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.db.models import F
from django.utils import timezone


class Fornecedor(models.Model):
    nome = models.CharField(max_length=120, unique=True)
    prazo_entrega_dias = models.PositiveSmallIntegerField(
        "prazo de entrega (dias)", default=3, help_text="Do pedido até a mercadoria chegar."
    )
    contato = models.CharField(max_length=120, blank=True)

    class Meta:
        ordering = ["nome"]
        verbose_name_plural = "fornecedores"

    def __str__(self) -> str:
        return self.nome


class Categoria(models.Model):
    nome = models.CharField(max_length=60, unique=True)

    class Meta:
        ordering = ["nome"]

    def __str__(self) -> str:
        return self.nome


class Produto(models.Model):
    class Unidade(models.TextChoices):
        UNIDADE = "un", "unidade"
        QUILO = "kg", "quilo"
        LITRO = "l", "litro"
        CAIXA = "cx", "caixa"

    sku = models.CharField("SKU", max_length=20, unique=True)
    nome = models.CharField(max_length=120)
    categoria = models.ForeignKey(Categoria, on_delete=models.PROTECT, related_name="produtos")
    fornecedor = models.ForeignKey(Fornecedor, on_delete=models.PROTECT, related_name="produtos")
    unidade = models.CharField(max_length=2, choices=Unidade.choices, default=Unidade.UNIDADE)
    custo = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    preco = models.DecimalField(
        "preço de venda", max_digits=10, decimal_places=2, validators=[MinValueValidator(0)]
    )
    saldo = models.DecimalField(max_digits=12, decimal_places=3, default=Decimal("0"))
    lote_minimo = models.DecimalField(
        "lote mínimo de compra",
        max_digits=10,
        decimal_places=3,
        default=Decimal("1"),
        help_text="A sugestão de compra é arredondada para múltiplos deste valor.",
    )
    ativo = models.BooleanField(default=True)

    class Meta:
        ordering = ["nome"]

    def __str__(self) -> str:
        return f"{self.nome} ({self.sku})"

    @property
    def valor_em_estoque(self) -> Decimal:
        return (self.saldo * self.custo).quantize(Decimal("0.01"))


class Movimento(models.Model):
    class Tipo(models.TextChoices):
        ENTRADA = "E", "entrada"
        SAIDA = "S", "saída (venda)"
        PERDA = "P", "perda/avaria"
        AJUSTE = "A", "ajuste de inventário"

    produto = models.ForeignKey(Produto, on_delete=models.CASCADE, related_name="movimentos")
    tipo = models.CharField(max_length=1, choices=Tipo.choices)
    quantidade = models.DecimalField(
        max_digits=12,
        decimal_places=3,
        help_text="Positiva. Em ajuste, informe o saldo contado no inventário.",
    )
    data = models.DateTimeField(default=timezone.now, db_index=True)
    observacao = models.CharField("observação", max_length=200, blank=True)

    class Meta:
        ordering = ["-data", "-id"]
        indexes = [models.Index(fields=["produto", "tipo", "data"])]

    def __str__(self) -> str:
        return f"{self.get_tipo_display()} de {self.quantidade} {self.produto.sku}"

    def efeito_no_saldo(self, saldo_atual: Decimal) -> Decimal:
        if self.tipo == self.Tipo.ENTRADA:
            return self.quantidade
        if self.tipo in (self.Tipo.SAIDA, self.Tipo.PERDA):
            return -self.quantidade
        return self.quantidade - saldo_atual  # ajuste: vira o saldo contado

    @classmethod
    def registrar(cls, produto: Produto, tipo: str, quantidade, **extra) -> "Movimento":
        """Grava o movimento e atualiza o saldo na mesma transação (sem corrida)."""
        with transaction.atomic():
            travado = Produto.objects.select_for_update().get(pk=produto.pk)
            mov = cls(produto=travado, tipo=tipo, quantidade=Decimal(str(quantidade)), **extra)
            delta = mov.efeito_no_saldo(travado.saldo)
            mov.save()
            Produto.objects.filter(pk=travado.pk).update(saldo=F("saldo") + delta)
        produto.refresh_from_db(fields=["saldo"])
        return mov


class Entrega(models.Model):
    """Pedido de entrega em domicílio. Consumido pelo projeto Rotas."""

    class Status(models.TextChoices):
        PENDENTE = "pendente", "pendente"
        EM_ROTA = "em_rota", "em rota"
        ENTREGUE = "entregue", "entregue"

    cliente = models.CharField(max_length=120)
    endereco = models.CharField("endereço", max_length=200)
    latitude = models.DecimalField(max_digits=9, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)
    data = models.DateField(default=timezone.localdate, db_index=True)
    peso_kg = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal("5"))
    janela_inicio = models.TimeField(null=True, blank=True)
    janela_fim = models.TimeField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.PENDENTE)

    class Meta:
        ordering = ["data", "id"]

    def __str__(self) -> str:
        return f"#{self.pk} {self.cliente} ({self.data:%d/%m})"
