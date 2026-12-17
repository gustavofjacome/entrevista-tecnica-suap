from django.contrib import admin

from .models import Acompanhamento, Estudante, HistoricoPEI, PEI


@admin.register(Estudante)
class EstudanteAdmin(admin.ModelAdmin):
    list_display = ("matricula", "nome", "curso", "necessidade", "ativo")
    list_filter = ("ativo", "necessidade", "curso")
    search_fields = ("matricula", "nome", "curso")
    filter_horizontal = ("docentes",)


@admin.register(PEI)
class PEIAdmin(admin.ModelAdmin):
    list_display = ("estudante", "periodo", "versao", "situacao", "autor")
    list_filter = ("situacao", "periodo")
    search_fields = ("estudante__nome", "estudante__matricula", "periodo")


@admin.register(HistoricoPEI)
class HistoricoPEIAdmin(admin.ModelAdmin):
    list_display = ("pei", "situacao_anterior", "situacao_nova", "usuario", "data_hora")
    list_filter = ("situacao_anterior", "situacao_nova")
    search_fields = ("pei__estudante__nome", "justificativa")


@admin.register(Acompanhamento)
class AcompanhamentoAdmin(admin.ModelAdmin):
    list_display = ("estudante", "data", "autor")
    list_filter = ("data",)
    search_fields = ("estudante__nome", "orientacao_pedagogica")
