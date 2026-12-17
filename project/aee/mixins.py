from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.exceptions import PermissionDenied

from .context_processors import obter_grupos_usuario


class GrupoRequeridoMixin(LoginRequiredMixin, UserPassesTestMixin):
    grupos_permitidos = ()

    def test_func(self):
        grupos = obter_grupos_usuario(self.request)
        return any(g in grupos for g in self.grupos_permitidos)

    def handle_no_permission(self):
        if self.request.user.is_authenticated:
            raise PermissionDenied(
                "Você não tem permissão para acessar esta página."
            )
        return super().handle_no_permission()


class EquipeAEERequiredMixin(GrupoRequeridoMixin):
    grupos_permitidos = ("equipe_aee",)


class CoordenacaoAEERequiredMixin(GrupoRequeridoMixin):
    grupos_permitidos = ("coordenacao_aee",)


class EquipeOuCoordenacaoAEERequiredMixin(GrupoRequeridoMixin):
    grupos_permitidos = ("equipe_aee", "coordenacao_aee")


class DocenteRequiredMixin(GrupoRequeridoMixin):
    grupos_permitidos = ("docente",)


class EstudanteAcessoMixin(LoginRequiredMixin, UserPassesTestMixin):
    def test_func(self):
        grupos = obter_grupos_usuario(self.request)
        if "equipe_aee" in grupos or "coordenacao_aee" in grupos:
            return True
        if "docente" in grupos:
            estudante = self.get_object()
            return estudante.docentes.filter(pk=self.request.user.pk).exists()
        return False

    def handle_no_permission(self):
        if self.request.user.is_authenticated:
            raise PermissionDenied(
                "Você não tem permissão para acessar os dados deste estudante."
            )
        return super().handle_no_permission()
