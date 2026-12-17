from django.contrib import messages
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import CreateView, DetailView, ListView, UpdateView

from aee.context_processors import obter_grupos_usuario
from aee.forms import EstudanteForm
from aee.mixins import (
    DocenteRequiredMixin,
    EquipeAEERequiredMixin,
    EstudanteAcessoMixin,
)
from aee.models import Estudante, NecessidadeEspecifica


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
        grupos = obter_grupos_usuario(self.request)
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
