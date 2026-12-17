from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from aee.forms import EstudanteForm
from aee.models import Estudante, NecessidadeEspecifica

User = get_user_model()


class EstudanteViewsTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.grupo_aee = Group.objects.create(name="equipe_aee")
        cls.grupo_coord = Group.objects.create(name="coordenacao_aee")
        cls.grupo_docente = Group.objects.create(name="docente")

        cls.aee_user = User.objects.create_user(username="aee_user", password="123")
        cls.aee_user.groups.add(cls.grupo_aee)

        cls.coord_user = User.objects.create_user(username="coord_user", password="123")
        cls.coord_user.groups.add(cls.grupo_coord)

        cls.prof_user = User.objects.create_user(username="prof_user", password="123")
        cls.prof_user.groups.add(cls.grupo_docente)

        cls.sem_grupo_user = User.objects.create_user(username="sem_grupo", password="123")

    def setUp(self):
        self.estudante_ativo = Estudante.objects.create(
            matricula="20261014040001",
            nome="Ana Clara Silva",
            data_nascimento=date(2008, 3, 15),
            curso="Informática",
            necessidade=NecessidadeEspecifica.TEA,
            ativo=True,
        )
        self.estudante_inativo = Estudante.objects.create(
            matricula="20261014040002",
            nome="Bruno Inativo",
            data_nascimento=date(2007, 6, 20),
            curso="Eletrotécnica",
            necessidade=NecessidadeEspecifica.TDAH,
            ativo=False,
        )

    def test_usuario_fora_de_equipe_aee_recebe_403(self):
        urls = [
            reverse("aee:estudante_list"),
            reverse("aee:estudante_create"),
            reverse("aee:estudante_update", kwargs={"pk": self.estudante_ativo.pk}),
            reverse("aee:estudante_inativar", kwargs={"pk": self.estudante_ativo.pk}),
        ]
        for usuario in (self.coord_user, self.prof_user, self.sem_grupo_user):
            self.client.force_login(usuario)
            for url in urls:
                response = self.client.get(url)
                self.assertEqual(
                    response.status_code,
                    403,
                    f"Esperado 403 para {usuario.username} em {url}",
                )
            post_inativar = self.client.post(
                reverse("aee:estudante_inativar", kwargs={"pk": self.estudante_ativo.pk})
            )
            self.assertEqual(post_inativar.status_code, 403)

    def test_usuario_anonimo_redireciona_para_login(self):
        response = self.client.get(reverse("aee:estudante_list"))
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse("login"), response["Location"])

    def test_cadastrar_estudante_com_modelform(self):
        self.client.force_login(self.aee_user)
        get_resp = self.client.get(reverse("aee:estudante_create"))
        self.assertEqual(get_resp.status_code, 200)
        self.assertIsInstance(get_resp.context["form"], EstudanteForm)

        payload = {
            "matricula": "20261014040010",
            "nome": "Carla Nova",
            "data_nascimento": "2008-08-12",
            "curso": "Administração",
            "necessidade": NecessidadeEspecifica.DEFICIENCIA_VISUAL,
            "docentes": [self.prof_user.pk],
        }
        response = self.client.post(reverse("aee:estudante_create"), data=payload)
        self.assertRedirects(response, reverse("aee:estudante_list"))

        criado = Estudante.objects.get(matricula="20261014040010")
        self.assertEqual(criado.nome, "Carla Nova")
        self.assertTrue(criado.ativo)
        self.assertEqual(list(criado.docentes.all()), [self.prof_user])

    def test_editar_estudante_com_modelform(self):
        self.client.force_login(self.aee_user)
        url = reverse("aee:estudante_update", kwargs={"pk": self.estudante_ativo.pk})
        payload = {
            "matricula": self.estudante_ativo.matricula,
            "nome": "Ana Clara Atualizada",
            "data_nascimento": "2008-03-15",
            "curso": "Sistemas para Internet",
            "necessidade": NecessidadeEspecifica.TDAH,
            "docentes": [self.prof_user.pk],
        }
        response = self.client.post(url, data=payload)
        self.assertRedirects(response, reverse("aee:estudante_list"))

        self.estudante_ativo.refresh_from_db()
        self.assertEqual(self.estudante_ativo.nome, "Ana Clara Atualizada")
        self.assertEqual(self.estudante_ativo.curso, "Sistemas para Internet")
        self.assertEqual(self.estudante_ativo.necessidade, NecessidadeEspecifica.TDAH)

    def test_matricula_somente_14_digitos_e_sem_duplicidade(self):
        self.client.force_login(self.aee_user)
        base_payload = {
            "nome": "Estudante Teste",
            "data_nascimento": "2008-05-01",
            "curso": "Informática",
            "necessidade": NecessidadeEspecifica.TEA,
        }

        for invalida in ("1234567890123", "123456789012345", "2026101404000A", "abc"):
            resp = self.client.post(
                reverse("aee:estudante_create"),
                data={**base_payload, "matricula": invalida},
            )
            self.assertEqual(resp.status_code, 200)
            self.assertIn("matricula", resp.context["form"].errors)

        resp_dup = self.client.post(
            reverse("aee:estudante_create"),
            data={**base_payload, "matricula": self.estudante_ativo.matricula},
        )
        self.assertEqual(resp_dup.status_code, 200)
        self.assertIn("matricula", resp_dup.context["form"].errors)
        self.assertIn(
            "Já existe um estudante cadastrado com esta matrícula.",
            resp_dup.context["form"].errors["matricula"],
        )

    def test_rejeita_data_nascimento_futura(self):
        self.client.force_login(self.aee_user)
        amanha = (timezone.localdate() + timedelta(days=1)).isoformat()
        resp = self.client.post(
            reverse("aee:estudante_create"),
            data={
                "matricula": "20261014040099",
                "nome": "Futuro Estudante",
                "data_nascimento": amanha,
                "curso": "Informática",
                "necessidade": NecessidadeEspecifica.TEA,
            },
        )
        self.assertEqual(resp.status_code, 200)
        self.assertIn("data_nascimento", resp.context["form"].errors)
        self.assertIn(
            "A data de nascimento não pode ser futura.",
            resp.context["form"].errors["data_nascimento"],
        )

    def test_lista_somente_ativos_por_padrao_busca_filtro_e_paginacao(self):
        self.client.force_login(self.aee_user)

        resp = self.client.get(reverse("aee:estudante_list"))
        self.assertEqual(resp.status_code, 200)
        nomes = [e.nome for e in resp.context["estudantes"]]
        self.assertIn("Ana Clara Silva", nomes)
        self.assertNotIn("Bruno Inativo", nomes)

        for i in range(1, 13):
            Estudante.objects.create(
                matricula=f"2026101405{i:04d}",
                nome=f"Estudante Extra {i:02d}",
                data_nascimento=date(2008, 1, 1),
                curso="Informática",
                necessidade=(
                    NecessidadeEspecifica.DEFICIENCIA_AUDITIVA
                    if i <= 3
                    else NecessidadeEspecifica.TDAH
                ),
                ativo=True,
            )

        resp_p1 = self.client.get(reverse("aee:estudante_list"))
        self.assertEqual(len(resp_p1.context["estudantes"]), 10)
        self.assertEqual(resp_p1.context["page_obj"].paginator.num_pages, 2)

        resp_p2 = self.client.get(reverse("aee:estudante_list"), {"page": 2})
        self.assertEqual(len(resp_p2.context["estudantes"]), 3)

        resp_nome = self.client.get(reverse("aee:estudante_list"), {"q": "Ana Clara"})
        self.assertEqual([e.nome for e in resp_nome.context["estudantes"]], ["Ana Clara Silva"])

        resp_mat = self.client.get(
            reverse("aee:estudante_list"), {"q": "20261014050002"}
        )
        self.assertEqual(
            [e.matricula for e in resp_mat.context["estudantes"]],
            ["20261014050002"],
        )

        resp_nec = self.client.get(
            reverse("aee:estudante_list"),
            {"necessidade": NecessidadeEspecifica.DEFICIENCIA_AUDITIVA},
        )
        self.assertEqual(resp_nec.context["total_encontrados"], 3)

    def test_inativar_estudante_sem_excluir_registro(self):
        self.client.force_login(self.aee_user)
        url = reverse("aee:estudante_inativar", kwargs={"pk": self.estudante_ativo.pk})

        get_resp = self.client.get(url)
        self.assertEqual(get_resp.status_code, 200)

        post_resp = self.client.post(url)
        self.assertRedirects(post_resp, reverse("aee:estudante_list"))

        self.assertTrue(Estudante.objects.filter(pk=self.estudante_ativo.pk).exists())
        self.estudante_ativo.refresh_from_db()
        self.assertFalse(self.estudante_ativo.ativo)

        list_resp = self.client.get(reverse("aee:estudante_list"))
        self.assertNotIn(self.estudante_ativo, list(list_resp.context["estudantes"]))
