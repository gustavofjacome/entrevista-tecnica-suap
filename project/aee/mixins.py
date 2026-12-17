from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.exceptions import PermissionDenied


class GrupoRequeridoMixin(LoginRequiredMixin, UserPassesTestMixin):
    grupos_permitidos = ()

    def test_func(self):
        return self.request.user.groups.filter(
            name__in=self.grupos_permitidos
        ).exists()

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
