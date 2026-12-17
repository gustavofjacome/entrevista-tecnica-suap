from datetime import date
from io import StringIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.test import TestCase

from aee.models import (
    Acompanhamento,
    Estudante,
    HistoricoPEI,
    NecessidadeEspecifica,
    PEI,
    SituacaoPEI,
)

User = get_user_model()


class ModelsTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user(username="aee_teste", password="123")
        cls.docente = User.objects.create_user(username="docente_teste", password="123")
        cls.estudante = Estudante.objects.create(
            matricula="20261014049999",
            nome="Maria Teste",
            data_nascimento=date(2008, 4, 10),
            curso="Informática",
            necessidade=NecessidadeEspecifica.TEA,
            ativo=True,
        )
        cls.estudante.docentes.add(cls.docente)

    def test_estudante_relacionamento_e_str(self):
        self.assertEqual(str(self.estudante), "Maria Teste (20261014049999)")
        self.assertTrue(self.estudante.ativo)
        self.assertEqual(list(self.docente.estudantes.all()), [self.estudante])

    def test_pei_e_historico(self):
        pei = PEI.objects.create(
            estudante=self.estudante,
            periodo="2026.2",
            objetivos="Desenvolver autonomia em atividades de leitura.",
            adaptacoes="Tempo estendido em avaliações e apoio visual.",
            autor=self.user,
        )
        self.assertEqual(pei.situacao, SituacaoPEI.RASCUNHO)
        self.assertEqual(pei.versao, 1)
        self.assertEqual(list(self.estudante.peis.all()), [pei])
        self.assertIn("Maria Teste", str(pei))

        historico = HistoricoPEI.objects.create(
            pei=pei,
            situacao_anterior=SituacaoPEI.RASCUNHO,
            situacao_nova=SituacaoPEI.EM_ANALISE,
            usuario=self.user,
            justificativa="Enviado para avaliação da coordenação.",
        )
        self.assertEqual(list(pei.historicos.all()), [historico])
        self.assertIsNotNone(historico.data_hora)
        self.assertIn("rascunho -> em_analise", str(historico))

    def test_situacoes_pei_choices(self):
        valores = [choice[0] for choice in SituacaoPEI.choices]
        self.assertEqual(valores, ["rascunho", "em_analise", "aprovado", "devolvido"])

    def test_acompanhamento(self):
        acomp = Acompanhamento.objects.create(
            estudante=self.estudante,
            data=date(2026, 8, 20),
            autor=self.user,
            orientacao_pedagogica="Utilizar roteiros objetivos em sala.",
            observacao_sigilosa="Informação clínica restrita à equipe AEE.",
        )
        self.assertEqual(list(self.estudante.acompanhamentos.all()), [acomp])
        self.assertIn("Maria Teste", str(acomp))


class PopularDadosCommandTestCase(TestCase):
    def test_popular_dados_cria_registros_esperados_e_eh_idempotente(self):
        out = StringIO()
        call_command("popular_dados", stdout=out)
        call_command("popular_dados", stdout=out)

        grupos = set(Group.objects.values_list("name", flat=True))
        self.assertEqual(grupos, {"equipe_aee", "coordenacao_aee", "docente"})

        esperados = {
            "aee1": "equipe_aee",
            "coord1": "coordenacao_aee",
            "prof1": "docente",
            "prof2": "docente",
        }
        for username, grupo in esperados.items():
            user = User.objects.get(username=username)
            self.assertTrue(user.check_password("prova123"))
            self.assertEqual(list(user.groups.values_list("name", flat=True)), [grupo])

        self.assertGreaterEqual(Estudante.objects.count(), 5)
        self.assertEqual(Estudante.objects.filter(ativo=False).count(), 1)
        for estudante in Estudante.objects.all():
            estudante.full_clean()

        prof1 = User.objects.get(username="prof1")
        self.assertEqual(prof1.estudantes.count(), 1)
