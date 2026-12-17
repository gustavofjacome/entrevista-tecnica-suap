from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Count, Exists, Max, OuterRef, Q, Subquery
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone
from django.views import View
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from .context_processors import obter_grupos_usuario

from .forms import (
    AcompanhamentoForm,
    EstudanteForm,
    PEICreateForm,
    PEIDevolverForm,
    PEIUpdateForm,
)
from .mixins import (
    CoordenacaoAEERequiredMixin,
    DocenteRequiredMixin,
    EquipeAEERequiredMixin,
    EquipeOuCoordenacaoAEERequiredMixin,
    EstudanteAcessoMixin,
)
from .models import Acompanhamento, Estudante, NecessidadeEspecifica, PEI, SituacaoPEI


def csrf_failure(request, reason=""):
    if request.path == reverse("login"):
        messages.warning(
            request,
            "O token de segurança da página de login expirou ou foi atualizado em outra aba. Tente entrar novamente.",
        )
        return redirect(request.get_full_path())
    return render(request, "403_csrf.html", {"reason": reason}, status=403)


class HomeRedirectView(LoginRequiredMixin, View):
    def get(self, request):
        grupos = obter_grupos_usuario(request)
        if "equipe_aee" in grupos or "coordenacao_aee" in grupos:
            return redirect("aee:painel")
        if "docente" in grupos:
            return redirect("aee:meus_estudantes")
        return redirect("aee:estudante_list")


class EstudanteListView(EquipeAEERequiredMixin, ListView):
    model = Estudante
    template_name = "aee/estudante_list.html"
    context_object_name = "estudantes"
    paginate_by = 10

    def get_queryset(self):
        queryset = Estudante.objects.prefetch_related("docentes")

        status = self.request.GET.get("status", "ativos").strip()
        if status == "inativos":
            queryset = queryset.filter(ativo=False)
        elif status != "todos":
            queryset = queryset.filter(ativo=True)

        q = self.request.GET.get("q", "").strip()
        if q:
            queryset = queryset.filter(
                Q(nome__icontains=q) | Q(matricula__icontains=q)
            )

        necessidade = self.request.GET.get("necessidade", "").strip()
        if necessidade:
            queryset = queryset.filter(necessidade=necessidade)

        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        status = self.request.GET.get("status", "ativos").strip()
        if status not in ("ativos", "inativos", "todos"):
            status = "ativos"

        query_params = self.request.GET.copy()
        query_params.pop("page", None)

        context.update(
            {
                "q": self.request.GET.get("q", "").strip(),
                "necessidade": self.request.GET.get("necessidade", "").strip(),
                "status": status,
                "necessidades": NecessidadeEspecifica.choices,
                "querystring": query_params.urlencode(),
                "total_encontrados": context["paginator"].count,
            }
        )
        return context


class EstudanteCreateView(EquipeAEERequiredMixin, CreateView):
    model = Estudante
    form_class = EstudanteForm
    template_name = "aee/estudante_form.html"
    success_url = reverse_lazy("aee:estudante_list")

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request, f"Estudante {self.object.nome} cadastrado com sucesso."
        )
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["titulo"] = "Cadastrar Estudante"
        context["texto_botao"] = "Cadastrar"
        return context


class EstudanteUpdateView(EquipeAEERequiredMixin, UpdateView):
    model = Estudante
    form_class = EstudanteForm
    template_name = "aee/estudante_form.html"
    success_url = reverse_lazy("aee:estudante_list")

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(
            self.request, f"Estudante {self.object.nome} atualizado com sucesso."
        )
        return response

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["titulo"] = f"Editar Estudante: {self.object.nome}"
        context["texto_botao"] = "Salvar alterações"
        return context


class EstudanteInativarView(EquipeAEERequiredMixin, View):
    template_name = "aee/estudante_confirm_inativar.html"

    def get(self, request, pk):
        estudante = get_object_or_404(Estudante, pk=pk)
        return render(request, self.template_name, {"estudante": estudante})

    def post(self, request, pk):
        estudante = get_object_or_404(Estudante, pk=pk)
        if estudante.ativo:
            estudante.ativo = False
            estudante.save(update_fields=["ativo"])
            messages.success(
                request, f"Estudante {estudante.nome} inativado com sucesso."
            )
        else:
            messages.info(
                request, f"O estudante {estudante.nome} já está inativo."
            )
        return redirect("aee:estudante_list")


def _contexto_detalhe_pei(request, pei, devolver_form=None):
    grupos_usuario = set(request.user.groups.values_list("name", flat=True))
    outras_versoes = PEI.objects.filter(
        estudante=pei.estudante,
        periodo=pei.periodo,
    ).order_by("-versao")
    return {
        "pei": pei,
        "historicos": pei.historicos.select_related("usuario").all(),
        "outras_versoes": outras_versoes,
        "devolver_form": devolver_form or PEIDevolverForm(),
        "eh_equipe_aee": "equipe_aee" in grupos_usuario,
        "eh_coordenacao_aee": "coordenacao_aee" in grupos_usuario,
    }


class PEIListView(EquipeOuCoordenacaoAEERequiredMixin, ListView):
    model = PEI
    template_name = "aee/pei_list.html"
    context_object_name = "peis"
    paginate_by = 10

    def get_queryset(self):
        queryset = PEI.objects.select_related("estudante", "autor")

        q = self.request.GET.get("q", "").strip()
        if q:
            queryset = queryset.filter(
                Q(estudante__nome__icontains=q)
                | Q(estudante__matricula__icontains=q)
                | Q(periodo__icontains=q)
            )

        situacao = self.request.GET.get("situacao", "").strip()
        if situacao:
            queryset = queryset.filter(situacao=situacao)

        return queryset

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        query_params = self.request.GET.copy()
        query_params.pop("page", None)
        context.update(
            {
                "q": self.request.GET.get("q", "").strip(),
                "situacao": self.request.GET.get("situacao", "").strip(),
                "situacoes": SituacaoPEI.choices,
                "querystring": query_params.urlencode(),
                "total_encontrados": context["paginator"].count,
                "eh_equipe_aee": self.request.user.groups.filter(
                    name="equipe_aee"
                ).exists(),
            }
        )
        return context


class PEICreateView(EquipeAEERequiredMixin, CreateView):
    model = PEI
    form_class = PEICreateForm
    template_name = "aee/pei_form.html"

    def form_valid(self, form):
        form.instance.situacao = SituacaoPEI.RASCUNHO
        form.instance.versao = 1
        form.instance.autor = self.request.user
        response = super().form_valid(form)
        messages.success(
            self.request,
            f"PEI {self.object.periodo} (v{self.object.versao}) criado em rascunho.",
        )
        return response

    def get_success_url(self):
        return reverse("aee:pei_detail", kwargs={"pk": self.object.pk})

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["titulo"] = "Novo PEI"
        context["texto_botao"] = "Criar PEI"
        return context


class PEIDetailView(EquipeOuCoordenacaoAEERequiredMixin, DetailView):
    model = PEI
    template_name = "aee/pei_detail.html"
    context_object_name = "pei"

    def get_queryset(self):
        return PEI.objects.select_related("estudante", "autor")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(_contexto_detalhe_pei(self.request, self.object))
        return context


class PEIUpdateView(EquipeAEERequiredMixin, UpdateView):
    model = PEI
    form_class = PEIUpdateForm
    template_name = "aee/pei_form.html"

    def get_queryset(self):
        return PEI.objects.select_related("estudante", "autor")

    def get_object(self, queryset=None):
        pei = super().get_object(queryset)
        if pei.situacao == SituacaoPEI.APROVADO:
            raise PermissionDenied(
                "PEI aprovado não pode ser editado. Crie uma nova versão."
            )
        if not pei.pode_editar:
            raise PermissionDenied(
                "PEI em análise não pode ser editado enquanto aguarda avaliação."
            )
        return pei

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, "PEI atualizado com sucesso.")
        return response

    def get_success_url(self):
        return reverse("aee:pei_detail", kwargs={"pk": self.object.pk})

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["titulo"] = (
            f"Editar PEI: {self.object.estudante.nome} — {self.object.periodo} (v{self.object.versao})"
        )
        context["texto_botao"] = "Salvar alterações"
        return context


class PEIEnviarAnaliseView(EquipeAEERequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        pei = get_object_or_404(PEI.objects.select_related("estudante", "autor"), pk=pk)
        try:
            pei.enviar_para_analise(request.user)
        except ValidationError as exc:
            for erro in exc.messages:
                messages.error(request, erro)
            return render(
                request,
                "aee/pei_detail.html",
                _contexto_detalhe_pei(request, pei),
                status=400,
            )

        messages.success(request, "PEI enviado para análise da coordenação.")
        return redirect("aee:pei_detail", pk=pei.pk)


class PEIAprovarView(CoordenacaoAEERequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        pei = get_object_or_404(PEI.objects.select_related("estudante", "autor"), pk=pk)
        justificativa = request.POST.get("justificativa", "")
        try:
            pei.aprovar(request.user, justificativa=justificativa)
        except ValidationError as exc:
            for erro in exc.messages:
                messages.error(request, erro)
            return render(
                request,
                "aee/pei_detail.html",
                _contexto_detalhe_pei(request, pei),
                status=400,
            )

        messages.success(request, "PEI aprovado com sucesso.")
        return redirect("aee:pei_detail", pk=pei.pk)


class PEIDevolverView(CoordenacaoAEERequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        pei = get_object_or_404(PEI.objects.select_related("estudante", "autor"), pk=pk)
        form = PEIDevolverForm(request.POST)
        if not form.is_valid():
            messages.error(
                request, "A justificativa é obrigatória para devolver o PEI."
            )
            return render(
                request,
                "aee/pei_detail.html",
                _contexto_detalhe_pei(request, pei, devolver_form=form),
                status=400,
            )

        try:
            pei.devolver(request.user, justificativa=form.cleaned_data["justificativa"])
        except ValidationError as exc:
            for erro in exc.messages:
                messages.error(request, erro)
            return render(
                request,
                "aee/pei_detail.html",
                _contexto_detalhe_pei(request, pei, devolver_form=form),
                status=400,
            )

        messages.success(request, "PEI devolvido à equipe AEE com justificativa.")
        return redirect("aee:pei_detail", pk=pei.pk)


class PEINovaVersaoView(EquipeAEERequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        pei = get_object_or_404(PEI.objects.select_related("estudante", "autor"), pk=pk)
        try:
            nova_versao = pei.criar_nova_versao(request.user)
        except ValidationError as exc:
            for erro in exc.messages:
                messages.error(request, erro)
            return render(
                request,
                "aee/pei_detail.html",
                _contexto_detalhe_pei(request, pei),
                status=400,
            )

        messages.success(
            request,
            f"Nova versão v{nova_versao.versao} criada em rascunho. A versão v{pei.versao} foi preservada.",
        )
        return redirect("aee:pei_detail", pk=nova_versao.pk)


class MeusEstudantesListView(DocenteRequiredMixin, ListView):
    model = Estudante
    template_name = "aee/meus_estudantes.html"
    context_object_name = "estudantes"
    paginate_by = 10

    def get_queryset(self):
        return Estudante.objects.filter(
            docentes=self.request.user,
            ativo=True,
        ).order_by("nome")


class EstudanteDetailView(EstudanteAcessoMixin, DetailView):
    model = Estudante
    template_name = "aee/estudante_detail.html"
    context_object_name = "estudante"

    def get_queryset(self):
        return Estudante.objects.prefetch_related("docentes")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        grupos = set(self.request.user.groups.values_list("name", flat=True))
        pode_ver_sigilo = "equipe_aee" in grupos or "coordenacao_aee" in grupos

        acompanhamentos = self.object.acompanhamentos.select_related(
            "autor"
        ).order_by("-data", "-id")
        if not pode_ver_sigilo:
            acompanhamentos = acompanhamentos.defer("observacao_sigilosa")

        context["acompanhamentos"] = acompanhamentos
        context["pode_ver_sigilo"] = pode_ver_sigilo
        if pode_ver_sigilo:
            context["peis"] = self.object.peis.select_related("autor").order_by(
                "-periodo", "-versao"
            )
        return context


class AcompanhamentoCreateView(EquipeAEERequiredMixin, CreateView):
    model = Acompanhamento
    form_class = AcompanhamentoForm
    template_name = "aee/acompanhamento_form.html"

    def get_estudante(self):
        if not hasattr(self, "_estudante"):
            self._estudante = get_object_or_404(Estudante, pk=self.kwargs["pk"])
        return self._estudante

    def form_valid(self, form):
        form.instance.estudante = self.get_estudante()
        form.instance.autor = self.request.user
        response = super().form_valid(form)
        messages.success(self.request, "Acompanhamento registrado com sucesso.")
        return response

    def get_success_url(self):
        return reverse("aee:estudante_detail", kwargs={"pk": self.kwargs["pk"]})

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["estudante"] = self.get_estudante()
        return context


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

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        hoje = timezone.localdate()
        rotulos_situacao = dict(SituacaoPEI.choices)

        estudantes_lista = list(context["estudantes"])
        total_acompanhamentos_geral = 0
        sem_pei_aprovado = 0
        com_pei_pendente = 0
        precisam_atencao = 0

        for estudante in estudantes_lista:
            total_acompanhamentos_geral += estudante.total_acompanhamentos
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
                sem_pei_aprovado += 1
                if estudante.ultimo_pei_situacao == SituacaoPEI.DEVOLVIDO:
                    motivos.append("PEI devolvido para ajustes")
                    com_pei_pendente += 1
                elif estudante.ultimo_pei_situacao == SituacaoPEI.EM_ANALISE:
                    motivos.append("PEI aguardando análise")
                    com_pei_pendente += 1
                elif estudante.ultimo_pei_situacao == SituacaoPEI.RASCUNHO:
                    motivos.append("PEI em rascunho")
                else:
                    motivos.append("Sem PEI cadastrado")

            if dias_sem_acomp is not None and dias_sem_acomp > 30:
                motivos.append(f"Há {dias_sem_acomp} dias sem acompanhamento")

            estudante.motivos_atencao = motivos
            estudante.precisa_atencao = bool(motivos)
            if estudante.precisa_atencao:
                precisam_atencao += 1

        context.update(
            {
                "estudantes": estudantes_lista,
                "total_estudantes_painel": len(estudantes_lista),
                "total_acompanhamentos_geral": total_acompanhamentos_geral,
                "sem_pei_aprovado": sem_pei_aprovado,
                "com_pei_pendente": com_pei_pendente,
                "precisam_atencao": precisam_atencao,
            }
        )
        return context
