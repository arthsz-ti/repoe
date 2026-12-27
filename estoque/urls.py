from django.urls import include, path
from rest_framework.routers import DefaultRouter

from . import api, views

router = DefaultRouter()
router.register("produtos", api.ProdutoViewSet, basename="api-produto")
router.register("compras", api.SugestaoViewSet, basename="api-compra")
router.register("movimentos", api.MovimentoViewSet, basename="api-movimento")
router.register("entregas", api.EntregaViewSet, basename="api-entrega")

urlpatterns = [
    path("", views.painel, name="painel"),
    path("produtos/", views.produtos, name="produtos"),
    path("produtos/<str:sku>/", views.produto, name="produto"),
    path("produtos/<str:sku>/movimentos/", views.registrar_movimento, name="registrar_movimento"),
    path("produtos/<str:sku>/preco/", views.preco, name="preco"),
    path("etiquetas/", views.etiquetas, name="etiquetas"),
    path("etiquetas/imprimir/", views.imprimir_etiquetas, name="imprimir_etiquetas"),
    path("compras/", views.compras, name="compras"),
    path("compras.csv", views.compras_csv, name="compras_csv"),
    path("api/", include(router.urls)),
]
