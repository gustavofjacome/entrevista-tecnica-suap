from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.utils import timezone


validar_matricula = RegexValidator(
    regex=r"^\d{14}$",
    message="A matrícula deve conter exatamente 14 dígitos numéricos.",
)


def validar_data_nascimento_nao_futura(value):
    if value and value > timezone.localdate():
        raise ValidationError("A data de nascimento não pode ser futura.")


class NecessidadeEspecifica(models.TextChoices):
    TEA = "tea", "Transtorno do Espectro Autista (TEA)"
    TDAH = "tdah", "TDAH"
    DEFICIENCIA_VISUAL = "deficiencia_visual", "Deficiência Visual"
    DEFICIENCIA_AUDITIVA = "deficiencia_auditiva", "Deficiência Auditiva"
    DEFICIENCIA_FISICA = "deficiencia_fisica", "Deficiência Física"
    DEFICIENCIA_INTELECTUAL = "deficiencia_intelectual", "Deficiência Intelectual"
    ALTAS_HABILIDADES = "altas_habilidades", "Altas Habilidades / Superdotação"
    TRANSTORNO_APRENDIZAGEM = "transtorno_aprendizagem", "Transtorno de Aprendizagem"
    OUTRA = "outra", "Outra"


class SituacaoPEI(models.TextChoices):
    RASCUNHO = "rascunho", "Rascunho"
    EM_ANALISE = "em_analise", "Em análise"
    APROVADO = "aprovado", "Aprovado"
    DEVOLVIDO = "devolvido", "Devolvido"


class Estudante(models.Model):
    Necessidade = NecessidadeEspecifica

    matricula = models.CharField(
        "Matrícula",
        max_length=14,
        unique=True,
        validators=[validar_matricula],
        error_messages={
            "unique": "Já existe um estudante cadastrado com esta matrícula.",
        },
        help_text="Informe exatamente 14 dígitos numéricos.",
    )
    nome = models.CharField("Nome", max_length=150)
    data_nascimento = models.DateField(
        "Data de nascimento",
        validators=[validar_data_nascimento_nao_futura],
    )
    curso = models.CharField("Curso", max_length=150)
    necessidade = models.CharField(
        "Necessidade específica",
        max_length=50,
        choices=NecessidadeEspecifica.choices,
    )
    ativo = models.BooleanField("Ativo", default=True)
    docentes = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name="estudantes",
        blank=True,
        verbose_name="Docentes",
    )

    class Meta:
        verbose_name = "Estudante"
        verbose_name_plural = "Estudantes"
        ordering = ["nome"]

    def __str__(self):
        return f"{self.nome} ({self.matricula})"


class PEI(models.Model):
    Situacao = SituacaoPEI

    estudante = models.ForeignKey(
        Estudante,
        on_delete=models.CASCADE,
        related_name="peis",
        verbose_name="Estudante",
    )
    periodo = models.CharField("Período", max_length=20, help_text="Ex: 2026.2")
    objetivos = models.TextField("Objetivos")
    adaptacoes = models.TextField("Adaptações")
    situacao = models.CharField(
        "Situação",
        max_length=20,
        choices=SituacaoPEI.choices,
        default=SituacaoPEI.RASCUNHO,
    )
    versao = models.PositiveIntegerField("Versão", default=1)
    autor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="peis_criados",
        verbose_name="Autor",
    )

    class Meta:
        verbose_name = "PEI"
        verbose_name_plural = "PEIs"
        ordering = ["-periodo", "-versao"]

    def __str__(self):
        return f"PEI {self.estudante.nome} - {self.periodo} (v{self.versao})"


class HistoricoPEI(models.Model):
    pei = models.ForeignKey(
        PEI,
        on_delete=models.CASCADE,
        related_name="historicos",
        verbose_name="PEI",
    )
    situacao_anterior = models.CharField(
        "Situação anterior",
        max_length=20,
        choices=SituacaoPEI.choices,
        blank=True,
        default="",
    )
    situacao_nova = models.CharField(
        "Situação nova",
        max_length=20,
        choices=SituacaoPEI.choices,
    )
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="historicos_pei",
        verbose_name="Usuário",
    )
    data_hora = models.DateTimeField("Data e hora", auto_now_add=True)
    justificativa = models.TextField("Justificativa", blank=True, default="")

    class Meta:
        verbose_name = "Histórico do PEI"
        verbose_name_plural = "Históricos dos PEIs"
        ordering = ["-data_hora"]

    def __str__(self):
        origem = self.situacao_anterior or "inicial"
        return f"{self.pei}: {origem} -> {self.situacao_nova}"


class Acompanhamento(models.Model):
    estudante = models.ForeignKey(
        Estudante,
        on_delete=models.CASCADE,
        related_name="acompanhamentos",
        verbose_name="Estudante",
    )
    data = models.DateField("Data", default=timezone.localdate)
    autor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="acompanhamentos",
        verbose_name="Autor",
    )
    orientacao_pedagogica = models.TextField("Orientação pedagógica")
    observacao_sigilosa = models.TextField(
        "Observação sigilosa",
        blank=True,
        default="",
    )

    class Meta:
        verbose_name = "Acompanhamento"
        verbose_name_plural = "Acompanhamentos"
        ordering = ["-data"]

    def __str__(self):
        return f"Acompanhamento de {self.estudante.nome} em {self.data}"
