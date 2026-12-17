def obter_grupos_usuario(request):
    if not request.user.is_authenticated:
        return set()
    if not hasattr(request, "_grupos_usuario_cache"):
        request._grupos_usuario_cache = set(
            request.user.groups.values_list("name", flat=True)
        )
    return request._grupos_usuario_cache


def perfis_usuario(request):
    grupos = obter_grupos_usuario(request)
    return {
        "eh_equipe_aee": "equipe_aee" in grupos,
        "eh_coordenacao_aee": "coordenacao_aee" in grupos,
        "eh_docente": "docente" in grupos,
    }
