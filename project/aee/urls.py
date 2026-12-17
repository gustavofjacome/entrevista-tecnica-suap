from django.urls import path
from django.views.generic import RedirectView

from .views import (
    EstudanteCreateView,
    EstudanteInativarView,
    EstudanteListView,
    EstudanteUpdateView,
)

app_name = "aee"

urlpatterns = [
    path("", RedirectView.as_view(pattern_name="aee:estudante_list", permanent=False), name="home"),
    path("estudantes/", EstudanteListView.as_view(), name="estudante_list"),
    path("estudantes/novo/", EstudanteCreateView.as_view(), name="estudante_create"),
    path("estudantes/<int:pk>/editar/", EstudanteUpdateView.as_view(), name="estudante_update"),
    path("estudantes/<int:pk>/inativar/", EstudanteInativarView.as_view(), name="estudante_inativar"),
]
