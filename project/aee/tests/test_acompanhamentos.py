from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from aee.models import Acompanhamento, Estudante, NecessidadeEspecifica

User = get_user_model()


class AcompanhamentoSigiloTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.grupo_aee = Group.objects.create(name="equipe_aee")
        cls.grupo_coord = Group.objects.create(name="coordenacao_aee")
        cls.grupo_docente = Group.objects.create(name="docente")

        cls.aee_user = User.objects.create_user(username="aee_acomp", password="123")
        cls.aee_user.groups.add(cls.grupo_aee)

        cls.coord_user = User.objects.create_user(username="coord_acomp", password="123")
        cls.coord_user.groups.add(cls.grupo_coord)

        cls.prof1 = User.objects.create_user(username="prof1_acomp", password="123")
        cls.prof1.groups.add(cls.grupo_docente)

        cls.prof2 = User.objects.create_user(username="prof2_acomp", password="123")
        cls.prof2.groups.add(cls.grupo_docente)

        cls.sem_grupo = User.objects.create_user(username="sem_grupo_acomp", password="123")

        cls.estudante_prof1 = Estudante.objects.create(
            matricula="20261014042001",
            nome="Estudante Vinculado Prof1",
            data_nascimento=date(2008, 3, 15),
            curso="Informática",
            necessidade=NecessidadeEspecifica.TEA,
            ativo=True,
        )
        cls.estudante_prof1.docentes.add(cls.prof1)

        cls.estudante_prof2 = Estudante.objects.create(
            matricula="20261014042002",
            nome="Estudante Vinculado Prof2",
            data_nascimento=date(2008, 4, 20),
            curso="Eletrotécnica",
            necessidade=NecessidadeEspecifica.TDAH,
            ativo=True,
        )
        cls.estudante_prof2.docentes.add(cls.prof2)

    def test_equipe_registra_acompanhamento_com_autor_automatico(self):
        self.client.force_login(self.aee_user)
        url = reverse(
            "aee:acompanhamento_create", kwargs={"pk": self.estudante_prof1.pk}
        )
        hoje = timezone.localdate().isoformat()
        resp = self.client.post(
            url,
            data={
                "data": hoje,
                "orientacao_pedagogica": "Usar roteiros passo a passo em aula.",
                "observacao_sigilosa": "Laudo clínico confidencial XYZ-999.",
            },
        )
        self.assertRedirects(
            resp, reverse("aee:estudante_detail", kwargs={"pk": self.estudante_prof1.pk})
        )

        acomp = Acompanhamento.objects.get(estudante=self.estudante_prof1)
        self.assertEqual(acomp.autor, self.aee_user)
        self.assertEqual(acomp.orientacao_pedagogica, "Usar roteiros passo a passo em aula.")
        self.assertEqual(acomp.observacao_sigilosa, "Laudo clínico confidencial XYZ-999.")

    def test_rejeita_data_futura_no_acompanhamento(self):
        self.client.force_login(self.aee_user)
        url = reverse(
            "aee:acompanhamento_create", kwargs={"pk": self.estudante_prof1.pk}
        )
        amanha = (timezone.localdate() + timedelta(days=1)).isoformat()
        resp = self.client.post(
            url,
            data={
                "data": amanha,
                "orientacao_pedagogica": "Orientação futura inválida.",
                "observacao_sigilosa": "",
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn("data", resp.context["form"].errors)
        self.assertIn(
            "A data do acompanhamento não pode ser futura.",
            resp.context["form"].errors["data"],
        )
        self.assertEqual(Acompanhamento.objects.count(), 0)

    def test_somente_equipe_aee_pode_registrar_acompanhamento(self):
        url = reverse(
            "aee:acompanhamento_create", kwargs={"pk": self.estudante_prof1.pk}
        )
        for usuario in (self.coord_user, self.prof1, self.prof2, self.sem_grupo):
            self.client.force_login(usuario)
            self.assertEqual(self.client.get(url).status_code, 403)
            self.assertEqual(
                self.client.post(
                    url,
                    data={
                        "data": timezone.localdate().isoformat(),
                        "orientacao_pedagogica": "Tentativa indevida",
                    },
                ).status_code,
                403,
            )

    def test_pagina_estudante_lista_acompanhamentos_do_mais_recente_ao_mais_antigo(self):
        hoje = timezone.localdate()
        antigo = Acompanhamento.objects.create(
            estudante=self.estudante_prof1,
            data=hoje - timedelta(days=10),
            autor=self.aee_user,
            orientacao_pedagogica="Orientação antiga",
            observacao_sigilosa="Sigilo antigo",
        )
        intermediario = Acompanhamento.objects.create(
            estudante=self.estudante_prof1,
            data=hoje - timedelta(days=3),
            autor=self.aee_user,
            orientacao_pedagogica="Orientação intermediária",
            observacao_sigilosa="Sigilo intermediário",
        )
        recente = Acompanhamento.objects.create(
            estudante=self.estudante_prof1,
            data=hoje,
            autor=self.aee_user,
            orientacao_pedagogica="Orientação mais recente",
            observacao_sigilosa="Sigilo recente",
        )

        self.client.force_login(self.prof1)
        resp = self.client.get(
            reverse("aee:estudante_detail", kwargs={"pk": self.estudante_prof1.pk})
        )
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(
            list(resp.context["acompanhamentos"]),
            [recente, intermediario, antigo],
        )

    def test_docente_vinculado_ve_orientacao_mas_observacao_sigilosa_nao_aparece_no_html(self):
        Acompanhamento.objects.create(
            estudante=self.estudante_prof1,
            data=timezone.localdate(),
            autor=self.aee_user,
            orientacao_pedagogica="Permitir entrega de atividades em formato oral.",
            observacao_sigilosa="SEGREDO_CLINICO_SIGILOSO_12345",
        )
        detail_url = reverse(
            "aee:estudante_detail", kwargs={"pk": self.estudante_prof1.pk}
        )

        self.client.force_login(self.prof1)
        resp_docente = self.client.get(detail_url)
        self.assertEqual(resp_docente.status_code, 200)
        self.assertContains(
            resp_docente, "Permitir entrega de atividades em formato oral."
        )
        self.assertNotContains(resp_docente, "SEGREDO_CLINICO_SIGILOSO_12345")
        self.assertNotContains(resp_docente, "Observação sigilosa")

        for usuario_aee in (self.aee_user, self.coord_user):
            self.client.force_login(usuario_aee)
            resp_aee = self.client.get(detail_url)
            self.assertEqual(resp_aee.status_code, 200)
            self.assertContains(
                resp_aee, "Permitir entrega de atividades em formato oral."
            )
            self.assertContains(resp_aee, "SEGREDO_CLINICO_SIGILOSO_12345")

    def test_docente_nao_vinculado_recebe_403_ou_404_mesmo_digitando_url(self):
        self.client.force_login(self.prof1)
        resp_outro = self.client.get(
            reverse("aee:estudante_detail", kwargs={"pk": self.estudante_prof2.pk})
        )
        self.assertIn(resp_outro.status_code, (403, 404))
        self.assertEqual(resp_outro.status_code, 403)

        resp_inexistente = self.client.get(
            reverse("aee:estudante_detail", kwargs={"pk": 999999})
        )
        self.assertEqual(resp_inexistente.status_code, 404)

        self.client.force_login(self.sem_grupo)
        resp_sem_grupo = self.client.get(
            reverse("aee:estudante_detail", kwargs={"pk": self.estudante_prof1.pk})
        )
        self.assertEqual(resp_sem_grupo.status_code, 403)

    def test_meus_estudantes_lista_apenas_vinculados_ao_docente(self):
        self.client.force_login(self.prof1)
        resp = self.client.get(reverse("aee:meus_estudantes"))
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(list(resp.context["estudantes"]), [self.estudante_prof1])
        self.assertNotContains(resp, self.estudante_prof2.nome)
