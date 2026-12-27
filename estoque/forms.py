from decimal import Decimal

from django import forms

from .models import Movimento, Produto


class MovimentoForm(forms.Form):
    tipo = forms.ChoiceField(choices=Movimento.Tipo.choices)
    quantidade = forms.DecimalField(min_value=Decimal("0.001"), max_digits=12, decimal_places=3)
    observacao = forms.CharField(max_length=200, required=False, label="Observação")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["tipo"].widget.attrs["class"] = "campo"
        self.fields["quantidade"].widget.attrs.update(
            {"class": "campo", "step": "0.001", "inputmode": "decimal"}
        )
        self.fields["observacao"].widget.attrs.update(
            {"class": "campo", "placeholder": "ex.: pedido 1234, inventário de sexta"}
        )


class CalculoPrecoForm(forms.Form):
    """Custo e porcentagens da calculadora. Só calcula, não grava nada."""

    custo = forms.DecimalField(
        min_value=Decimal("0.01"), max_digits=10, decimal_places=2, label="Custo (R$)"
    )
    imposto = forms.DecimalField(min_value=0, max_value=99, decimal_places=2, label="Imposto (%)")
    cartao = forms.DecimalField(
        min_value=0, max_value=99, decimal_places=2, label="Taxa do cartão (%)"
    )
    despesa = forms.DecimalField(
        min_value=0, max_value=99, decimal_places=2, label="Despesa da loja (%)"
    )
    lucro = forms.DecimalField(
        min_value=0, max_value=99, decimal_places=2, label="Lucro desejado (%)"
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in self.fields.values():
            campo.widget.attrs.update({"class": "campo", "step": "0.01", "inputmode": "decimal"})


class PrecoForm(forms.ModelForm):
    class Meta:
        model = Produto
        fields = ["custo", "preco"]
