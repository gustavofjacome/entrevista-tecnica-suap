from django import forms
from django.contrib.auth import get_user_model
from django.utils import timezone

from .models import Acompanhamento, Estudante, PEI

User = get_user_model()


class EstudanteForm(forms.ModelForm):
    data_nascimento = forms.DateField(
        label="Data de nascimento",
        input_formats=["%Y-%m-%d", "%d/%m/%Y"],
        widget=forms.DateInput(
            format="%Y-%m-%d",
            attrs={"type": "date"},
        ),
    )

    class Meta:
        model = Estudante
        fields = [
            "matricula",
            "nome",
            "data_nascimento",
            "curso",
            "necessidade",
            "docentes",
        ]
        widgets = {
            "matricula": forms.TextInput(
                attrs={
                    "inputmode": "numeric",
                    "placeholder": "Ex: 20261014040001",
                }
            ),
            "nome": forms.TextInput(attrs={"placeholder": "Nome completo do estudante"}),
            "curso": forms.TextInput(
                attrs={"placeholder": "Ex: Técnico Integrado em Informática"}
            ),
            "docentes": forms.CheckboxSelectMultiple(),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["docentes"].queryset = User.objects.filter(
            groups__name="docente"
        ).order_by("first_name", "username")
        self.fields["docentes"].required = False

    def clean_matricula(self):
        matricula = (self.cleaned_data.get("matricula") or "").strip()
        if not matricula.isdigit() or len(matricula) != 14:
            raise forms.ValidationError(
                "A matrícula deve conter exatamente 14 dígitos numéricos."
            )

        qs = Estudante.objects.filter(matricula=matricula)
        if self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError(
                "Já existe um estudante cadastrado com esta matrícula."
            )
        return matricula

    def clean_data_nascimento(self):
        data_nascimento = self.cleaned_data.get("data_nascimento")
        if data_nascimento and data_nascimento > timezone.localdate():
            raise forms.ValidationError("A data de nascimento não pode ser futura.")
        return data_nascimento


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
