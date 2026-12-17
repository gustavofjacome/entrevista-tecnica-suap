def perfis_usuario(request):
    if not request.user.is_authenticated:
        return {
            "eh_equipe_aee": False,
            "eh_coordenacao_aee": False,
            "eh_docente": False,
        }
    grupos = set(request.user.groups.values_list("name", flat=True))
    return {
        "eh_equipe_aee": "equipe_aee" in grupos,
        "eh_coordenacao_aee": "coordenacao_aee" in grupos,
        "eh_docente": "docente" in grupos,
    }
