from django import forms
from django.utils import timezone

from aee.models import Acompanhamento


class AcompanhamentoForm(forms.ModelForm):
    data = forms.DateField(
        label="Data",
        initial=timezone.localdate,
        input_formats=["%Y-%m-%d", "%d/%m/%Y"],
        widget=forms.DateInput(
            format="%Y-%m-%d",
            attrs={"type": "date"},
        ),
    )

    class Meta:
        model = Acompanhamento
        fields = ["data", "orientacao_pedagogica", "observacao_sigilosa"]
        widgets = {
            "orientacao_pedagogica": forms.Textarea(
                attrs={
                    "rows": 4,
                    "placeholder": "Orientações pedagógicas visíveis aos docentes vinculados...",
                }
            ),
            "observacao_sigilosa": forms.Textarea(
                attrs={
                    "rows": 4,
                    "placeholder": "Observações sigilosas (restritas à equipe/coordenação AEE)...",
                }
            ),
        }

    def clean_data(self):
        data = self.cleaned_data.get("data")
        if data and data > timezone.localdate():
            raise forms.ValidationError(
                "A data do acompanhamento não pode ser futura."
            )
        return data
