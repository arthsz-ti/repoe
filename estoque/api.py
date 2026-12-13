"""API REST (Django REST Framework).

Autenticação por sessão (navegador) ou token:
    python manage.py drf_create_token <usuario>
    curl -H "Authorization: Token <token>" http://localhost:8000/api/produtos/
"""

from datetime import date

from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from . import servicos
from .models import Entrega, Movimento, Produto


class AnaliseSerializer(serializers.Serializer):
    situacao = serializers.CharField(source="analise.situacao.value")
    demanda_dia = serializers.FloatField(source="analise.previsao.demanda_dia")
    tendencia_dia = serializers.FloatField(source="analise.previsao.tendencia_dia")
    estoque_seguranca = serializers.FloatField(source="analise.estoque_seguranca")
    ponto_pedido = serializers.FloatField(source="analise.ponto_pedido")
    estoque_maximo = serializers.FloatField(source="analise.estoque_maximo")
    cobertura_dias = serializers.FloatField(source="analise.cobertura_dias", allow_null=True)
    sugestao_compra = serializers.DecimalField(
        source="analise.sugestao_compra", max_digits=12, decimal_places=3
    )


class ProdutoSerializer(serializers.ModelSerializer):
    categoria = serializers.StringRelatedField()
    fornecedor = serializers.StringRelatedField()

    class Meta:
        model = Produto
        fields = [
            "sku",
            "nome",
            "categoria",
            "fornecedor",
            "unidade",
            "custo",
            "preco",
            "saldo",
            "lote_minimo",
        ]


class SugestaoSerializer(serializers.Serializer):
    sku = serializers.CharField(source="produto.sku")
    produto = serializers.CharField(source="produto.nome")
    fornecedor = serializers.CharField(source="produto.fornecedor.nome")
    saldo = serializers.DecimalField(source="produto.saldo", max_digits=12, decimal_places=3)
    comprar = serializers.DecimalField(
        source="analise.sugestao_compra", max_digits=12, decimal_places=3
    )
    custo_total = serializers.DecimalField(max_digits=12, decimal_places=2, source="custo_sugestao")
    situacao = serializers.CharField(source="analise.situacao.value")


class MovimentoSerializer(serializers.ModelSerializer):
    sku = serializers.SlugRelatedField(
        source="produto", slug_field="sku", queryset=Produto.objects.all()
    )

    class Meta:
        model = Movimento
        fields = ["id", "sku", "tipo", "quantidade", "data", "observacao"]
        read_only_fields = ["id"]

    def validate_quantidade(self, valor):
        if valor <= 0:
            raise serializers.ValidationError("A quantidade deve ser positiva.")
        return valor

    def create(self, dados):
        produto = dados.pop("produto")
        return Movimento.registrar(produto, dados.pop("tipo"), dados.pop("quantidade"), **dados)


class EntregaSerializer(serializers.ModelSerializer):
    latitude = serializers.FloatField()
    longitude = serializers.FloatField()
    peso_kg = serializers.FloatField()

    class Meta:
        model = Entrega
        fields = [
            "id",
            "cliente",
            "endereco",
            "latitude",
            "longitude",
            "data",
            "peso_kg",
            "janela_inicio",
            "janela_fim",
            "status",
        ]


class ProdutoViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ProdutoSerializer
    lookup_field = "sku"
    queryset = Produto.objects.filter(ativo=True).select_related("categoria", "fornecedor")

    @action(detail=True)
    def reposicao(self, request, sku=None):
        item = servicos.analisar_produto(self.get_object())
        return Response(AnaliseSerializer(item).data)


class SugestaoViewSet(viewsets.ViewSet):
    """Lista de compra sugerida (somente produtos que precisam de reposição)."""

    def list(self, request):
        itens = [i for i in servicos.analisar_produtos() if i.analise.sugestao_compra > 0]
        return Response(SugestaoSerializer(itens, many=True).data)


class MovimentoViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    serializer_class = MovimentoSerializer
    queryset = Movimento.objects.select_related("produto")


class EntregaViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Entregas do dia. Filtros: ?data=AAAA-MM-DD&status=pendente"""

    serializer_class = EntregaSerializer
    pagination_class = None
    http_method_names = ["get", "patch", "head", "options"]

    def get_queryset(self):
        qs = Entrega.objects.all()
        texto = self.request.query_params.get("data")
        if texto:
            try:
                qs = qs.filter(data=date.fromisoformat(texto))
            except ValueError:
                return Entrega.objects.none()
        situacao = self.request.query_params.get("status")
        if situacao:
            qs = qs.filter(status=situacao)
        return qs

    def list(self, request, *args, **kwargs):
        texto = request.query_params.get("data")
        if texto:
            try:
                date.fromisoformat(texto)
            except ValueError:
                return Response(
                    {"data": "Use o formato AAAA-MM-DD."}, status=status.HTTP_400_BAD_REQUEST
                )
        return super().list(request, *args, **kwargs)
