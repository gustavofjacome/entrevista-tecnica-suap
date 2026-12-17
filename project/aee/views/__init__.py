from .acompanhamentos import AcompanhamentoCreateView
from .comum import HomeRedirectView, csrf_failure
from .estudantes import (
    EstudanteCreateView,
    EstudanteDetailView,
    EstudanteInativarView,
    EstudanteListView,
    EstudanteUpdateView,
    MeusEstudantesListView,
)
from .painel import PainelEquipeView
from .peis import (
    PEIAprovarView,
    PEICreateView,
    PEIDetailView,
    PEIDevolverView,
    PEIEnviarAnaliseView,
    PEIListView,
    PEINovaVersaoView,
    PEIUpdateView,
)

__all__ = [
    "AcompanhamentoCreateView",
    "EstudanteCreateView",
    "EstudanteDetailView",
    "EstudanteInativarView",
    "EstudanteListView",
    "EstudanteUpdateView",
    "HomeRedirectView",
    "MeusEstudantesListView",
    "PEIAprovarView",
    "PEICreateView",
    "PEIDetailView",
    "PEIDevolverView",
    "PEIEnviarAnaliseView",
    "PEIListView",
    "PEINovaVersaoView",
    "PEIUpdateView",
    "PainelEquipeView",
    "csrf_failure",
]
