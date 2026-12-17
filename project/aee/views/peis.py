from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views import View
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from aee.context_processors import obter_grupos_usuario
from aee.forms import PEICreateForm, PEIDevolverForm, PEIUpdateForm
from aee.mixins import (
    CoordenacaoAEERequiredMixin,
    EquipeAEERequiredMixin,
    EquipeOuCoordenacaoAEERequiredMixin,
)
from aee.models import PEI, SituacaoPEI


def _contexto_detalhe_pei(request, pei, devolver_form=None):
    grupos = obter_grupos_usuario(request)
    outras_versoes = PEI.objects.filter(
        estudante=pei.estudante,
        periodo=pei.periodo,
    ).order_by("-versao")
    return {
        "pei": pei,
        "historicos": pei.historicos.select_related("usuario").all(),
        "outras_versoes": outras_versoes,
        "devolver_form": devolver_form or PEIDevolverForm(),
        "eh_equipe_aee": "equipe_aee" in grupos,
        "eh_coordenacao_aee": "coordenacao_aee" in grupos,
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


class PEITransicaoBaseView(View):
    http_method_names = ["post"]

    def get_pei(self, pk):
        return get_object_or_404(PEI.objects.select_related("estudante", "autor"), pk=pk)

    def render_erro(self, request, pei, erros, devolver_form=None):
        for erro in erros:
            messages.error(request, erro)
        return render(
            request,
            "aee/pei_detail.html",
            _contexto_detalhe_pei(request, pei, devolver_form=devolver_form),
            status=400,
        )


class PEIEnviarAnaliseView(EquipeAEERequiredMixin, PEITransicaoBaseView):
    def post(self, request, pk):
        pei = self.get_pei(pk)
        try:
            pei.enviar_para_analise(request.user)
        except ValidationError as exc:
            return self.render_erro(request, pei, exc.messages)

        messages.success(request, "PEI enviado para análise da coordenação.")
        return redirect("aee:pei_detail", pk=pei.pk)


class PEIAprovarView(CoordenacaoAEERequiredMixin, PEITransicaoBaseView):
    def post(self, request, pk):
        pei = self.get_pei(pk)
        try:
            pei.aprovar(request.user, justificativa=request.POST.get("justificativa", ""))
        except ValidationError as exc:
            return self.render_erro(request, pei, exc.messages)

        messages.success(request, "PEI aprovado com sucesso.")
        return redirect("aee:pei_detail", pk=pei.pk)


class PEIDevolverView(CoordenacaoAEERequiredMixin, PEITransicaoBaseView):
    def post(self, request, pk):
        pei = self.get_pei(pk)
        form = PEIDevolverForm(request.POST)
        if not form.is_valid():
            return self.render_erro(
                request,
                pei,
                ["A justificativa é obrigatória para devolver o PEI."],
                devolver_form=form,
            )

        try:
            pei.devolver(request.user, justificativa=form.cleaned_data["justificativa"])
        except ValidationError as exc:
            return self.render_erro(request, pei, exc.messages, devolver_form=form)

        messages.success(request, "PEI devolvido à equipe AEE com justificativa.")
        return redirect("aee:pei_detail", pk=pei.pk)


class PEINovaVersaoView(EquipeAEERequiredMixin, PEITransicaoBaseView):
    def post(self, request, pk):
        pei = self.get_pei(pk)
        try:
            nova_versao = pei.criar_nova_versao(request.user)
        except ValidationError as exc:
            return self.render_erro(request, pei, exc.messages)

        messages.success(
            request,
            f"Nova versão v{nova_versao.versao} criada em rascunho. A versão v{pei.versao} foi preservada.",
        )
        return redirect("aee:pei_detail", pk=nova_versao.pk)
