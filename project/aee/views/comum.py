from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views import View

from aee.context_processors import obter_grupos_usuario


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
