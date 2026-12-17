from datetime import date

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse

from aee.models import Estudante, HistoricoPEI, NecessidadeEspecifica, PEI, SituacaoPEI

User = get_user_model()


class PEIFluxoAprovacaoTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.grupo_aee = Group.objects.create(name="equipe_aee")
        cls.grupo_coord = Group.objects.create(name="coordenacao_aee")
        cls.grupo_docente = Group.objects.create(name="docente")

        cls.aee_user = User.objects.create_user(username="aee_pei", password="123")
        cls.aee_user.groups.add(cls.grupo_aee)

        cls.coord_user = User.objects.create_user(username="coord_pei", password="123")
        cls.coord_user.groups.add(cls.grupo_coord)

        cls.docente_user = User.objects.create_user(username="docente_pei", password="123")
        cls.docente_user.groups.add(cls.grupo_docente)

        cls.estudante = Estudante.objects.create(
            matricula="20261014041111",
            nome="Estudante PEI",
            data_nascimento=date(2008, 2, 10),
            curso="Informática",
            necessidade=NecessidadeEspecifica.TEA,
            ativo=True,
        )

    def _criar_pei(self, periodo="2026.2", situacao=SituacaoPEI.RASCUNHO, versao=1):
        return PEI.objects.create(
            estudante=self.estudante,
            periodo=periodo,
            objetivos="Objetivos iniciais",
            adaptacoes="Adaptações iniciais",
            situacao=situacao,
            versao=versao,
            autor=self.aee_user,
        )

    def test_equipe_cria_pei_em_rascunho_versao_1_e_rejeita_duplicado_no_periodo(self):
        self.client.force_login(self.aee_user)
        payload = {
            "estudante": self.estudante.pk,
            "periodo": "2026.2",
            "objetivos": "Desenvolver autonomia em leitura.",
            "adaptacoes": "Material ampliado e tempo estendido.",
        }
        resp = self.client.post(reverse("aee:pei_create"), data=payload)
        pei = PEI.objects.get(estudante=self.estudante, periodo="2026.2")
        self.assertRedirects(resp, reverse("aee:pei_detail", kwargs={"pk": pei.pk}))
        self.assertEqual(pei.situacao, SituacaoPEI.RASCUNHO)
        self.assertEqual(pei.versao, 1)
        self.assertEqual(pei.autor, self.aee_user)

        resp_dup = self.client.post(reverse("aee:pei_create"), data=payload)
        self.assertEqual(resp_dup.status_code, 200)
        self.assertIn("periodo", resp_dup.context["form"].errors)
        self.assertEqual(
            PEI.objects.filter(estudante=self.estudante, periodo="2026.2").count(), 1
        )

    def test_fluxo_completo_envio_devolucao_com_justificativa_reenvio_aprovacao_e_historico(self):
        pei = self._criar_pei()

        self.client.force_login(self.aee_user)
        resp = self.client.post(
            reverse("aee:pei_enviar_analise", kwargs={"pk": pei.pk})
        )
        self.assertRedirects(resp, reverse("aee:pei_detail", kwargs={"pk": pei.pk}))
        pei.refresh_from_db()
        self.assertEqual(pei.situacao, SituacaoPEI.EM_ANALISE)

        self.client.force_login(self.coord_user)
        resp = self.client.post(
            reverse("aee:pei_devolver", kwargs={"pk": pei.pk}),
            data={"justificativa": "Detalhar melhor as adaptações avaliativas."},
        )
        self.assertRedirects(resp, reverse("aee:pei_detail", kwargs={"pk": pei.pk}))
        pei.refresh_from_db()
        self.assertEqual(pei.situacao, SituacaoPEI.DEVOLVIDO)

        self.client.force_login(self.aee_user)
        resp_edit = self.client.post(
            reverse("aee:pei_update", kwargs={"pk": pei.pk}),
            data={
                "objetivos": "Objetivos revisados",
                "adaptacoes": "Provas com tempo estendido e sala separada.",
            },
        )
        self.assertRedirects(resp_edit, reverse("aee:pei_detail", kwargs={"pk": pei.pk}))

        resp_reenvio = self.client.post(
            reverse("aee:pei_enviar_analise", kwargs={"pk": pei.pk})
        )
        self.assertRedirects(resp_reenvio, reverse("aee:pei_detail", kwargs={"pk": pei.pk}))
        pei.refresh_from_db()
        self.assertEqual(pei.situacao, SituacaoPEI.EM_ANALISE)

        self.client.force_login(self.coord_user)
        resp_aprov = self.client.post(
            reverse("aee:pei_aprovar", kwargs={"pk": pei.pk})
        )
        self.assertRedirects(resp_aprov, reverse("aee:pei_detail", kwargs={"pk": pei.pk}))
        pei.refresh_from_db()
        self.assertEqual(pei.situacao, SituacaoPEI.APROVADO)

        historicos = list(pei.historicos.order_by("data_hora", "id"))
        self.assertEqual(len(historicos), 4)

        esperado = [
            (SituacaoPEI.RASCUNHO, SituacaoPEI.EM_ANALISE, self.aee_user, ""),
            (
                SituacaoPEI.EM_ANALISE,
                SituacaoPEI.DEVOLVIDO,
                self.coord_user,
                "Detalhar melhor as adaptações avaliativas.",
            ),
            (SituacaoPEI.DEVOLVIDO, SituacaoPEI.EM_ANALISE, self.aee_user, ""),
            (SituacaoPEI.EM_ANALISE, SituacaoPEI.APROVADO, self.coord_user, ""),
        ]
        for reg, (ant, nova, usuario, just) in zip(historicos, esperado):
            self.assertEqual(reg.situacao_anterior, ant)
            self.assertEqual(reg.situacao_nova, nova)
            self.assertEqual(reg.usuario, usuario)
            self.assertEqual(reg.justificativa, just)
            self.assertIsNotNone(reg.data_hora)

    def test_devolucao_sem_justificativa_eh_recusada(self):
        pei = self._criar_pei(situacao=SituacaoPEI.EM_ANALISE)
        self.client.force_login(self.coord_user)

        for invalida in ("", "   "):
            resp = self.client.post(
                reverse("aee:pei_devolver", kwargs={"pk": pei.pk}),
                data={"justificativa": invalida},
            )
            self.assertEqual(resp.status_code, 400)
            pei.refresh_from_db()
            self.assertEqual(pei.situacao, SituacaoPEI.EM_ANALISE)
            self.assertEqual(pei.historicos.count(), 0)

    def test_transicoes_por_perfil_errado_sao_recusadas_com_403(self):
        pei_rascunho = self._criar_pei(periodo="2026.1", situacao=SituacaoPEI.RASCUNHO)
        pei_analise = self._criar_pei(periodo="2026.2", situacao=SituacaoPEI.EM_ANALISE)
        pei_aprovado = self._criar_pei(periodo="2026.3", situacao=SituacaoPEI.APROVADO)

        self.client.force_login(self.aee_user)
        self.assertEqual(
            self.client.post(reverse("aee:pei_aprovar", kwargs={"pk": pei_analise.pk})).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                reverse("aee:pei_devolver", kwargs={"pk": pei_analise.pk}),
                data={"justificativa": "Tentativa indevida"},
            ).status_code,
            403,
        )

        self.client.force_login(self.coord_user)
        self.assertEqual(self.client.get(reverse("aee:pei_create")).status_code, 403)
        self.assertEqual(
            self.client.post(
                reverse("aee:pei_enviar_analise", kwargs={"pk": pei_rascunho.pk})
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(
                reverse("aee:pei_update", kwargs={"pk": pei_rascunho.pk})
            ).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(
                reverse("aee:pei_nova_versao", kwargs={"pk": pei_aprovado.pk})
            ).status_code,
            403,
        )

        self.client.force_login(self.docente_user)
        self.assertEqual(self.client.get(reverse("aee:pei_list")).status_code, 403)
        self.assertEqual(
            self.client.get(reverse("aee:pei_detail", kwargs={"pk": pei_analise.pk})).status_code,
            403,
        )
        self.assertEqual(
            self.client.post(reverse("aee:pei_aprovar", kwargs={"pk": pei_analise.pk})).status_code,
            403,
        )

        pei_rascunho.refresh_from_db()
        pei_analise.refresh_from_db()
        self.assertEqual(pei_rascunho.situacao, SituacaoPEI.RASCUNHO)
        self.assertEqual(pei_analise.situacao, SituacaoPEI.EM_ANALISE)
        self.assertEqual(HistoricoPEI.objects.count(), 0)

    def test_transicoes_invalidas_sao_recusadas_mesmo_em_requisicao_direta(self):
        pei_rascunho = self._criar_pei(periodo="2026.1", situacao=SituacaoPEI.RASCUNHO)
        pei_aprovado = self._criar_pei(periodo="2026.2", situacao=SituacaoPEI.APROVADO)
        pei_analise = self._criar_pei(periodo="2026.3", situacao=SituacaoPEI.EM_ANALISE)

        self.client.force_login(self.coord_user)
        self.assertEqual(
            self.client.post(reverse("aee:pei_aprovar", kwargs={"pk": pei_rascunho.pk})).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                reverse("aee:pei_devolver", kwargs={"pk": pei_rascunho.pk}),
                data={"justificativa": "Inválida"},
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                reverse("aee:pei_devolver", kwargs={"pk": pei_aprovado.pk}),
                data={"justificativa": "Inválida"},
            ).status_code,
            400,
        )

        self.client.force_login(self.aee_user)
        self.assertEqual(
            self.client.post(
                reverse("aee:pei_enviar_analise", kwargs={"pk": pei_analise.pk})
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                reverse("aee:pei_enviar_analise", kwargs={"pk": pei_aprovado.pk})
            ).status_code,
            400,
        )
        self.assertEqual(
            self.client.post(
                reverse("aee:pei_nova_versao", kwargs={"pk": pei_rascunho.pk})
            ).status_code,
            400,
        )

        self.assertEqual(HistoricoPEI.objects.count(), 0)

    def test_requisicoes_get_nao_alteram_situacao(self):
        pei_rascunho = self._criar_pei(periodo="2026.1", situacao=SituacaoPEI.RASCUNHO)
        pei_analise = self._criar_pei(periodo="2026.2", situacao=SituacaoPEI.EM_ANALISE)
        pei_aprovado = self._criar_pei(periodo="2026.3", situacao=SituacaoPEI.APROVADO)

        self.client.force_login(self.aee_user)
        self.assertEqual(
            self.client.get(
                reverse("aee:pei_enviar_analise", kwargs={"pk": pei_rascunho.pk})
            ).status_code,
            405,
        )
        self.assertEqual(
            self.client.get(
                reverse("aee:pei_nova_versao", kwargs={"pk": pei_aprovado.pk})
            ).status_code,
            405,
        )

        self.client.force_login(self.coord_user)
        self.assertEqual(
            self.client.get(reverse("aee:pei_aprovar", kwargs={"pk": pei_analise.pk})).status_code,
            405,
        )
        self.assertEqual(
            self.client.get(reverse("aee:pei_devolver", kwargs={"pk": pei_analise.pk})).status_code,
            405,
        )

        pei_rascunho.refresh_from_db()
        pei_analise.refresh_from_db()
        pei_aprovado.refresh_from_db()
        self.assertEqual(pei_rascunho.situacao, SituacaoPEI.RASCUNHO)
        self.assertEqual(pei_analise.situacao, SituacaoPEI.EM_ANALISE)
        self.assertEqual(pei_aprovado.situacao, SituacaoPEI.APROVADO)
        self.assertEqual(PEI.objects.count(), 3)
        self.assertEqual(HistoricoPEI.objects.count(), 0)

    def test_pei_aprovado_nao_pode_ser_editado_e_nova_versao_preserva_anterior(self):
        pei_v1 = self._criar_pei(periodo="2026.2", situacao=SituacaoPEI.APROVADO, versao=1)

        self.client.force_login(self.aee_user)
        edit_url = reverse("aee:pei_update", kwargs={"pk": pei_v1.pk})
        self.assertEqual(self.client.get(edit_url).status_code, 403)
        self.assertEqual(
            self.client.post(
                edit_url,
                data={"objetivos": "Alterado indevidamente", "adaptacoes": "X"},
            ).status_code,
            403,
        )
        pei_v1.refresh_from_db()
        self.assertEqual(pei_v1.objetivos, "Objetivos iniciais")

        resp = self.client.post(
            reverse("aee:pei_nova_versao", kwargs={"pk": pei_v1.pk})
        )
        pei_v2 = PEI.objects.get(
            estudante=self.estudante, periodo="2026.2", versao=2
        )
        self.assertRedirects(resp, reverse("aee:pei_detail", kwargs={"pk": pei_v2.pk}))
        self.assertEqual(pei_v2.situacao, SituacaoPEI.RASCUNHO)
        self.assertEqual(pei_v2.versao, 2)
        self.assertEqual(pei_v2.objetivos, pei_v1.objetivos)
        self.assertEqual(pei_v2.adaptacoes, pei_v1.adaptacoes)

        pei_v1.refresh_from_db()
        self.assertEqual(pei_v1.situacao, SituacaoPEI.APROVADO)
        self.assertEqual(pei_v1.versao, 1)

        resp_dup = self.client.post(
            reverse("aee:pei_nova_versao", kwargs={"pk": pei_v1.pk})
        )
        self.assertEqual(resp_dup.status_code, 400)
        self.assertEqual(
            PEI.objects.filter(estudante=self.estudante, periodo="2026.2").count(), 2
        )
