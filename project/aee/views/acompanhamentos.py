from django.contrib import messages
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.views.generic import CreateView

from aee.forms import AcompanhamentoForm
from aee.mixins import EquipeAEERequiredMixin
from aee.models import Acompanhamento, Estudante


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
