from datetime import date

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand
from django.db import transaction

from aee.models import Estudante, NecessidadeEspecifica

SENHA_PADRAO = "prova123"

GRUPOS = (
    "equipe_aee",
    "coordenacao_aee",
    "docente",
)

USUARIOS = (
    {
        "username": "aee1",
        "first_name": "Equipe",
        "last_name": "AEE",
        "email": "aee1@exemplo.edu.br",
        "grupo": "equipe_aee",
    },
    {
        "username": "coord1",
        "first_name": "Coordenação",
        "last_name": "AEE",
        "email": "coord1@exemplo.edu.br",
        "grupo": "coordenacao_aee",
    },
    {
        "username": "prof1",
        "first_name": "Docente",
        "last_name": "Um",
        "email": "prof1@exemplo.edu.br",
        "grupo": "docente",
    },
    {
        "username": "prof2",
        "first_name": "Docente",
        "last_name": "Dois",
        "email": "prof2@exemplo.edu.br",
        "grupo": "docente",
    },
)

ESTUDANTES = (
    {
        "matricula": "20261014040001",
        "nome": "Ana Clara Silva",
        "data_nascimento": date(2008, 3, 15),
        "curso": "Técnico Integrado em Informática",
        "necessidade": NecessidadeEspecifica.TEA,
        "ativo": True,
        "docentes": ("prof1",),
    },
    {
        "matricula": "20261014040002",
        "nome": "Bruno Henrique Souza",
        "data_nascimento": date(2007, 7, 22),
        "curso": "Técnico Integrado em Eletrotécnica",
        "necessidade": NecessidadeEspecifica.TDAH,
        "ativo": True,
        "docentes": ("prof2",),
    },
    {
        "matricula": "20261014040003",
        "nome": "Carla Beatriz Oliveira",
        "data_nascimento": date(2009, 1, 10),
        "curso": "Técnico Integrado em Administração",
        "necessidade": NecessidadeEspecifica.DEFICIENCIA_VISUAL,
        "ativo": True,
        "docentes": ("prof2",),
    },
    {
        "matricula": "20261014040004",
        "nome": "Daniel Lucas Pereira",
        "data_nascimento": date(2006, 11, 5),
        "curso": "Licenciatura em Matemática",
        "necessidade": NecessidadeEspecifica.DEFICIENCIA_AUDITIVA,
        "ativo": True,
        "docentes": (),
    },
    {
        "matricula": "20261014040005",
        "nome": "Eduarda Fernanda Costa",
        "data_nascimento": date(2005, 5, 30),
        "curso": "Técnico Subsequente em Edificações",
        "necessidade": NecessidadeEspecifica.DEFICIENCIA_FISICA,
        "ativo": False,
        "docentes": (),
    },
)


class Command(BaseCommand):
    help = "Popula grupos, usuários e estudantes iniciais para o sistema AEE."

    @transaction.atomic
    def handle(self, *args, **options):
        User = get_user_model()

        grupos = {}
        for nome_grupo in GRUPOS:
            grupo, _ = Group.objects.get_or_create(name=nome_grupo)
            grupos[nome_grupo] = grupo

        usuarios = {}
        for dados in USUARIOS:
            user, _ = User.objects.get_or_create(
                username=dados["username"],
                defaults={
                    "first_name": dados["first_name"],
                    "last_name": dados["last_name"],
                    "email": dados["email"],
                },
            )
            user.first_name = dados["first_name"]
            user.last_name = dados["last_name"]
            user.email = dados["email"]
            user.set_password(SENHA_PADRAO)
            user.save()
            user.groups.set([grupos[dados["grupo"]]])
            usuarios[dados["username"]] = user

        for dados in ESTUDANTES:
            estudante, _ = Estudante.objects.update_or_create(
                matricula=dados["matricula"],
                defaults={
                    "nome": dados["nome"],
                    "data_nascimento": dados["data_nascimento"],
                    "curso": dados["curso"],
                    "necessidade": dados["necessidade"],
                    "ativo": dados["ativo"],
                },
            )
            estudante.full_clean()
            docentes_vinculados = [usuarios[u] for u in dados["docentes"]]
            estudante.docentes.set(docentes_vinculados)

        self.stdout.write(
            self.style.SUCCESS(
                f"Dados populados com sucesso: {len(grupos)} grupos, "
                f"{len(usuarios)} usuários e {len(ESTUDANTES)} estudantes."
            )
        )
