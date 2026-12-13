from decimal import Decimal

from django import forms

from .models import Movimento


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
