from django import forms
from django.contrib.auth import get_user_model
from django.utils import timezone

from aee.models import Estudante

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
