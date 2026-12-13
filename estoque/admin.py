from django.contrib import admin

from .models import Categoria, Entrega, Fornecedor, Movimento, Produto


@admin.register(Fornecedor)
class FornecedorAdmin(admin.ModelAdmin):
    list_display = ["nome", "prazo_entrega_dias", "contato"]
    search_fields = ["nome"]


@admin.register(Categoria)
class CategoriaAdmin(admin.ModelAdmin):
    search_fields = ["nome"]


@admin.register(Produto)
class ProdutoAdmin(admin.ModelAdmin):
    list_display = ["sku", "nome", "categoria", "fornecedor", "saldo", "custo", "preco", "ativo"]
    list_filter = ["categoria", "fornecedor", "ativo"]
    search_fields = ["sku", "nome"]
    readonly_fields = ["saldo"]


@admin.register(Movimento)
class MovimentoAdmin(admin.ModelAdmin):
    list_display = ["data", "produto", "tipo", "quantidade", "observacao"]
    list_filter = ["tipo"]
    search_fields = ["produto__sku", "produto__nome"]
    date_hierarchy = "data"

    def has_change_permission(self, request, obj=None):
        return False  # movimentos são imutáveis: corrija com um ajuste

    def save_model(self, request, obj, form, change):
        # passa pelo mesmo caminho da tela e da API, para o saldo ficar certo
        novo = Movimento.registrar(
            obj.produto, obj.tipo, obj.quantidade, data=obj.data, observacao=obj.observacao
        )
        obj.pk = novo.pk


@admin.register(Entrega)
class EntregaAdmin(admin.ModelAdmin):
    list_display = ["id", "data", "cliente", "endereco", "peso_kg", "status"]
    list_filter = ["status", "data"]
