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


class DocenteRequiredMixin(GrupoRequeridoMixin):
    grupos_permitidos = ("docente",)


class EstudanteAcessoMixin(LoginRequiredMixin, UserPassesTestMixin):
    def test_func(self):
        user = self.request.user
        grupos = set(user.groups.values_list("name", flat=True))
        if "equipe_aee" in grupos or "coordenacao_aee" in grupos:
            return True
        if "docente" in grupos:
            estudante = self.get_object()
            return estudante.docentes.filter(pk=user.pk).exists()
        return False

    def handle_no_permission(self):
        if self.request.user.is_authenticated:
            raise PermissionDenied(
                "Você não tem permissão para acessar os dados deste estudante."
            )
        return super().handle_no_permission()
