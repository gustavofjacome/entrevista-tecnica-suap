from django import forms

from aee.models import Estudante, PEI


class PEICreateForm(forms.ModelForm):
    class Meta:
        model = PEI
        fields = ["estudante", "periodo", "objetivos", "adaptacoes"]
        widgets = {
            "periodo": forms.TextInput(attrs={"placeholder": "Ex: 2026.2"}),
            "objetivos": forms.Textarea(
                attrs={"rows": 4, "placeholder": "Descreva os objetivos pedagógicos..."}
            ),
            "adaptacoes": forms.Textarea(
                attrs={
                    "rows": 4,
                    "placeholder": "Descreva as adaptações curriculares e metodológicas...",
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["estudante"].queryset = Estudante.objects.filter(
            ativo=True
        ).order_by("nome")

    def clean_periodo(self):
        return (self.cleaned_data.get("periodo") or "").strip()

    def clean(self):
        cleaned_data = super().clean()
        estudante = cleaned_data.get("estudante")
        periodo = cleaned_data.get("periodo")
        if estudante and periodo:
            if PEI.objects.filter(estudante=estudante, periodo=periodo).exists():
                self.add_error(
                    "periodo",
                    "Já existe um PEI cadastrado para este estudante neste período.",
                )
        return cleaned_data


class PEIUpdateForm(forms.ModelForm):
    class Meta:
        model = PEI
        fields = ["objetivos", "adaptacoes"]
        widgets = {
            "objetivos": forms.Textarea(attrs={"rows": 4}),
            "adaptacoes": forms.Textarea(attrs={"rows": 4}),
        }


class PEIDevolverForm(forms.Form):
    justificativa = forms.CharField(
        label="Justificativa da devolução",
        required=True,
        error_messages={
            "required": "A justificativa é obrigatória para devolver o PEI.",
        },
        widget=forms.Textarea(
            attrs={
                "rows": 3,
                "placeholder": "Informe os ajustes necessários para reenvio do PEI...",
            }
        ),
    )

    def clean_justificativa(self):
        justificativa = (self.cleaned_data.get("justificativa") or "").strip()
        if not justificativa:
            raise forms.ValidationError(
                "A justificativa é obrigatória para devolver o PEI."
            )
        return justificativa
