from django.db.models import Count, Exists, Max, OuterRef, Subquery
from django.utils import timezone
from django.views.generic import ListView

from aee.mixins import EquipeOuCoordenacaoAEERequiredMixin
from aee.models import Estudante, PEI, SituacaoPEI


class PainelEquipeView(EquipeOuCoordenacaoAEERequiredMixin, ListView):
    model = Estudante
    template_name = "aee/painel.html"
    context_object_name = "estudantes"

    def get_queryset(self):
        ultimo_pei = PEI.objects.filter(estudante=OuterRef("pk")).order_by(
            "-periodo", "-versao"
        )
        pei_aprovado = PEI.objects.filter(
            estudante=OuterRef("pk"),
            situacao=SituacaoPEI.APROVADO,
        )
        return (
            Estudante.objects.filter(ativo=True)
            .annotate(
                total_acompanhamentos=Count("acompanhamentos", distinct=True),
                ultimo_acompanhamento=Max("acompanhamentos__data"),
                ultimo_pei_id=Subquery(ultimo_pei.values("pk")[:1]),
                ultimo_pei_situacao=Subquery(ultimo_pei.values("situacao")[:1]),
                ultimo_pei_periodo=Subquery(ultimo_pei.values("periodo")[:1]),
                tem_pei_aprovado=Exists(pei_aprovado),
            )
            .filter(total_acompanhamentos__gt=0)
            .order_by("ultimo_acompanhamento", "nome")
        )

    @staticmethod
    def _enriquecer_estudante(estudante, hoje, rotulos_situacao):
        dias_sem_acomp = (
            (hoje - estudante.ultimo_acompanhamento).days
            if estudante.ultimo_acompanhamento
            else None
        )
        estudante.dias_sem_acompanhamento = dias_sem_acomp
        estudante.ultimo_pei_situacao_label = (
            rotulos_situacao.get(estudante.ultimo_pei_situacao, "Sem PEI")
            if estudante.ultimo_pei_situacao
            else "Sem PEI"
        )

        motivos = []
        if not estudante.tem_pei_aprovado:
            if estudante.ultimo_pei_situacao == SituacaoPEI.DEVOLVIDO:
                motivos.append("PEI devolvido para ajustes")
            elif estudante.ultimo_pei_situacao == SituacaoPEI.EM_ANALISE:
                motivos.append("PEI aguardando análise")
            elif estudante.ultimo_pei_situacao == SituacaoPEI.RASCUNHO:
                motivos.append("PEI em rascunho")
            else:
                motivos.append("Sem PEI cadastrado")

        if dias_sem_acomp is not None and dias_sem_acomp > 30:
            motivos.append(f"Há {dias_sem_acomp} dias sem acompanhamento")

        estudante.motivos_atencao = motivos
        estudante.precisa_atencao = bool(motivos)
        return estudante

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        hoje = timezone.localdate()
        rotulos_situacao = dict(SituacaoPEI.choices)

        estudantes_lista = [
            self._enriquecer_estudante(estudante, hoje, rotulos_situacao)
            for estudante in context["estudantes"]
        ]

        context.update(
            {
                "estudantes": estudantes_lista,
                "total_estudantes_painel": len(estudantes_lista),
                "total_acompanhamentos_geral": sum(
                    e.total_acompanhamentos for e in estudantes_lista
                ),
                "sem_pei_aprovado": sum(
                    1 for e in estudantes_lista if not e.tem_pei_aprovado
                ),
                "precisam_atencao": sum(
                    1 for e in estudantes_lista if e.precisa_atencao
                ),
            }
        )
        return context
