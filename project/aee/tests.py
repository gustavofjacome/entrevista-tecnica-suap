from datetime import date, timedelta
from io import StringIO

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone

from aee.forms import EstudanteForm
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
    def setUp(self):
        self.user = User.objects.create_user(username="aee_teste", password="123")
        self.docente = User.objects.create_user(username="docente_teste", password="123")
        self.estudante = Estudante.objects.create(
            matricula="20261014049999",
            nome="Maria Teste",
            data_nascimento=date(2008, 4, 10),
            curso="Informática",
            necessidade=NecessidadeEspecifica.TEA,
            ativo=True,
        )
        self.estudante.docentes.add(self.docente)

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
        # Segunda execução para garantir idempotência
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


class CodespacesCsrfTestCase(TestCase):
    def test_admin_login_com_csrf_via_codespaces(self):
        User.objects.create_superuser(
            username="admin_teste",
            email="admin@exemplo.edu.br",
            password="123",
        )
        client = Client(enforce_csrf_checks=True)
        host = "exemplo-8000.app.github.dev"
        origin = f"https://{host}"
        headers = {
            "HTTP_HOST": "localhost:8000",
            "HTTP_X_FORWARDED_HOST": host,
            "HTTP_X_FORWARDED_PROTO": "https",
        }

        get_response = client.get("/admin/login/?next=/admin/", **headers)
        self.assertEqual(get_response.status_code, 200)
        csrf_token = client.cookies["csrftoken"].value

        post_response = client.post(
            "/admin/login/",
            data={
                "username": "admin_teste",
                "password": "123",
                "next": "/admin/",
                "csrfmiddlewaretoken": csrf_token,
            },
            HTTP_ORIGIN=origin,
            HTTP_REFERER=f"{origin}/admin/login/?next=/admin/",
            **headers,
        )
        self.assertEqual(post_response.status_code, 302)
        self.assertEqual(post_response["Location"], "/admin/")

    def test_admin_login_com_csrf_via_https_localhost(self):
        User.objects.create_superuser(
            username="admin_local",
            email="admin_local@exemplo.edu.br",
            password="123",
        )
        client = Client(enforce_csrf_checks=True)
        origin = "https://localhost:8000"
        headers = {
            "HTTP_HOST": "localhost:8000",
            "HTTP_X_FORWARDED_PROTO": "https",
        }

        get_response = client.get("/admin/login/?next=/admin/", **headers)
        self.assertEqual(get_response.status_code, 200)
        csrf_token = client.cookies["csrftoken"].value

        post_response = client.post(
            "/admin/login/",
            data={
                "username": "admin_local",
                "password": "123",
                "next": "/admin/",
                "csrfmiddlewaretoken": csrf_token,
            },
            HTTP_ORIGIN=origin,
            HTTP_REFERER=f"{origin}/admin/login/?next=/admin/",
            **headers,
        )
        self.assertEqual(post_response.status_code, 302)
        self.assertEqual(post_response["Location"], "/admin/")


class EstudanteViewsTestCase(TestCase):
    def setUp(self):
        self.grupo_aee = Group.objects.create(name="equipe_aee")
        self.grupo_coord = Group.objects.create(name="coordenacao_aee")
        self.grupo_docente = Group.objects.create(name="docente")

        self.aee_user = User.objects.create_user(username="aee_user", password="123")
        self.aee_user.groups.add(self.grupo_aee)

        self.coord_user = User.objects.create_user(username="coord_user", password="123")
        self.coord_user.groups.add(self.grupo_coord)

        self.prof_user = User.objects.create_user(username="prof_user", password="123")
        self.prof_user.groups.add(self.grupo_docente)

        self.sem_grupo_user = User.objects.create_user(username="sem_grupo", password="123")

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

        # Lista padrão mostra apenas ativos
        resp = self.client.get(reverse("aee:estudante_list"))
        self.assertEqual(resp.status_code, 200)
        nomes = [e.nome for e in resp.context["estudantes"]]
        self.assertIn("Ana Clara Silva", nomes)
        self.assertNotIn("Bruno Inativo", nomes)

        # Cria mais 12 estudantes ativos para testar busca, filtro e paginação de 10 em 10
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

        # Paginação de 10 em 10 (total: 13 ativos -> pág 1 tem 10, pág 2 tem 3)
        resp_p1 = self.client.get(reverse("aee:estudante_list"))
        self.assertEqual(len(resp_p1.context["estudantes"]), 10)
        self.assertEqual(resp_p1.context["page_obj"].paginator.num_pages, 2)

        resp_p2 = self.client.get(reverse("aee:estudante_list"), {"page": 2})
        self.assertEqual(len(resp_p2.context["estudantes"]), 3)

        # Busca por nome
        resp_nome = self.client.get(reverse("aee:estudante_list"), {"q": "Ana Clara"})
        self.assertEqual([e.nome for e in resp_nome.context["estudantes"]], ["Ana Clara Silva"])

        # Busca por matrícula
        resp_mat = self.client.get(
            reverse("aee:estudante_list"), {"q": "20261014050002"}
        )
        self.assertEqual(
            [e.matricula for e in resp_mat.context["estudantes"]],
            ["20261014050002"],
        )

        # Filtro por necessidade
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
