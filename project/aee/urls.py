from django.urls import path

from .views import (
    AcompanhamentoCreateView,
    EstudanteCreateView,
    EstudanteDetailView,
    EstudanteInativarView,
    EstudanteListView,
    EstudanteUpdateView,
    HomeRedirectView,
    MeusEstudantesListView,
    PEIAprovarView,
    PEICreateView,
    PEIDetailView,
    PEIDevolverView,
    PEIEnviarAnaliseView,
    PEIListView,
    PEINovaVersaoView,
    PEIUpdateView,
    PainelEquipeView,
)

app_name = "aee"

urlpatterns = [
    path("", HomeRedirectView.as_view(), name="home"),
    path("painel/", PainelEquipeView.as_view(), name="painel"),
    path("estudantes/", EstudanteListView.as_view(), name="estudante_list"),
    path("estudantes/novo/", EstudanteCreateView.as_view(), name="estudante_create"),
    path("estudantes/<int:pk>/", EstudanteDetailView.as_view(), name="estudante_detail"),
    path("estudantes/<int:pk>/editar/", EstudanteUpdateView.as_view(), name="estudante_update"),
    path("estudantes/<int:pk>/inativar/", EstudanteInativarView.as_view(), name="estudante_inativar"),
    path(
        "estudantes/<int:pk>/acompanhamentos/novo/",
        AcompanhamentoCreateView.as_view(),
        name="acompanhamento_create",
    ),
    path("meus-estudantes/", MeusEstudantesListView.as_view(), name="meus_estudantes"),
    path("peis/", PEIListView.as_view(), name="pei_list"),
    path("peis/novo/", PEICreateView.as_view(), name="pei_create"),
    path("peis/<int:pk>/", PEIDetailView.as_view(), name="pei_detail"),
    path("peis/<int:pk>/editar/", PEIUpdateView.as_view(), name="pei_update"),
    path("peis/<int:pk>/enviar-analise/", PEIEnviarAnaliseView.as_view(), name="pei_enviar_analise"),
    path("peis/<int:pk>/aprovar/", PEIAprovarView.as_view(), name="pei_aprovar"),
    path("peis/<int:pk>/devolver/", PEIDevolverView.as_view(), name="pei_devolver"),
    path("peis/<int:pk>/nova-versao/", PEINovaVersaoView.as_view(), name="pei_nova_versao"),
]
