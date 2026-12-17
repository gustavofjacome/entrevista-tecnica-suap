from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from aee.models import (
    Acompanhamento,
    Estudante,
    NecessidadeEspecifica,
    PEI,
    SituacaoPEI,
)

User = get_user_model()


class PainelEquipeTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.grupo_aee = Group.objects.create(name="equipe_aee")
        cls.grupo_coord = Group.objects.create(name="coordenacao_aee")
        cls.grupo_docente = Group.objects.create(name="docente")

        cls.aee_user = User.objects.create_user(username="aee_painel", password="123")
        cls.aee_user.groups.add(cls.grupo_aee)

        cls.coord_user = User.objects.create_user(username="coord_painel", password="123")
        cls.coord_user.groups.add(cls.grupo_coord)

        cls.docente_user = User.objects.create_user(username="docente_painel", password="123")
        cls.docente_user.groups.add(cls.grupo_docente)

        cls.sem_grupo = User.objects.create_user(username="sem_grupo_painel", password="123")

        cls.ativo_com_acomp = Estudante.objects.create(
            matricula="20261014043001",
            nome="Ativo Com Acompanhamento",
            data_nascimento=date(2008, 2, 10),
            curso="Informática",
            necessidade=NecessidadeEspecifica.TEA,
            ativo=True,
        )
        cls.ativo_sem_acomp = Estudante.objects.create(
            matricula="20261014043002",
            nome="Ativo Sem Acompanhamento",
            data_nascimento=date(2008, 3, 10),
            curso="Administração",
            necessidade=NecessidadeEspecifica.TDAH,
            ativo=True,
        )
        cls.inativo_com_acomp = Estudante.objects.create(
            matricula="20261014043003",
            nome="Inativo Com Acompanhamento",
            data_nascimento=date(2007, 4, 10),
            curso="Eletrotécnica",
            necessidade=NecessidadeEspecifica.DEFICIENCIA_VISUAL,
            ativo=False,
        )

        hoje = timezone.localdate()
        Acompanhamento.objects.create(
            estudante=cls.ativo_com_acomp,
            data=hoje - timedelta(days=40),
            autor=cls.aee_user,
            orientacao_pedagogica="Primeira orientação",
        )
        Acompanhamento.objects.create(
            estudante=cls.ativo_com_acomp,
            data=hoje - timedelta(days=5),
            autor=cls.aee_user,
            orientacao_pedagogica="Segunda orientação",
        )
        Acompanhamento.objects.create(
            estudante=cls.inativo_com_acomp,
            data=hoje - timedelta(days=2),
            autor=cls.aee_user,
            orientacao_pedagogica="Orientação de inativo",
        )

    def test_somente_equipe_e_coordenacao_acessam_painel(self):
        url = reverse("aee:painel")

        resp_anon = self.client.get(url)
        self.assertEqual(resp_anon.status_code, 302)
        self.assertIn(reverse("login"), resp_anon["Location"])

        for permitido in (self.aee_user, self.coord_user):
            self.client.force_login(permitido)
            self.assertEqual(self.client.get(url).status_code, 200)

        for bloqueado in (self.docente_user, self.sem_grupo):
            self.client.force_login(bloqueado)
            self.assertEqual(self.client.get(url).status_code, 403)

    def test_painel_exibe_apenas_estudantes_ativos_com_acompanhamentos(self):
        self.client.force_login(self.aee_user)
        resp = self.client.get(reverse("aee:painel"))
        self.assertEqual(resp.status_code, 200)

        estudantes = resp.context["estudantes"]
        self.assertEqual([e.pk for e in estudantes], [self.ativo_com_acomp.pk])
        self.assertEqual(estudantes[0].total_acompanhamentos, 2)
        self.assertEqual(
            estudantes[0].ultimo_acompanhamento,
            timezone.localdate() - timedelta(days=5),
        )
        self.assertTrue(estudantes[0].precisa_atencao)

        self.assertContains(resp, "Ativo Com Acompanhamento")
        self.assertNotContains(resp, "Ativo Sem Acompanhamento")
        self.assertNotContains(resp, "Inativo Com Acompanhamento")

    def test_painel_nao_possui_consultas_n_mais_1(self):
        self.client.force_login(self.aee_user)
        url = reverse("aee:painel")

        with CaptureQueriesContext(connection) as ctx_inicial:
            resp_inicial = self.client.get(url)
        self.assertEqual(resp_inicial.status_code, 200)
        queries_iniciais = len(ctx_inicial)

        hoje = timezone.localdate()
        for i in range(1, 11):
            est = Estudante.objects.create(
                matricula=f"2026101406{i:04d}",
                nome=f"Estudante Painel {i:02d}",
                data_nascimento=date(2008, 1, 1),
                curso="Informática",
                necessidade=NecessidadeEspecifica.TEA,
                ativo=True,
            )
            Acompanhamento.objects.create(
                estudante=est,
                data=hoje - timedelta(days=i),
                autor=self.aee_user,
                orientacao_pedagogica=f"Orientação {i}",
            )
            PEI.objects.create(
                estudante=est,
                periodo="2026.2",
                objetivos="Obj",
                adaptacoes="Adap",
                situacao=SituacaoPEI.APROVADO if i % 2 == 0 else SituacaoPEI.EM_ANALISE,
                autor=self.aee_user,
            )

        with CaptureQueriesContext(connection) as ctx_expandido:
            resp_expandido = self.client.get(url)
        self.assertEqual(resp_expandido.status_code, 200)
        self.assertEqual(resp_expandido.context["total_estudantes_painel"], 11)
        self.assertEqual(len(ctx_expandido), queries_iniciais)

    def test_painel_possui_marcacao_acessivel(self):
        self.client.force_login(self.coord_user)
        resp = self.client.get(reverse("aee:painel"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, 'href="#conteudo-principal"')
        self.assertContains(resp, 'aria-label="Navegação principal"')
        self.assertContains(resp, "<caption>")
        self.assertContains(resp, '<th scope="col">')
        self.assertContains(resp, '<th scope="row"')
        self.assertContains(
            resp, 'aria-label="Ver detalhes de Ativo Com Acompanhamento"'
        )
