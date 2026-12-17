from datetime import date, timedelta
from io import StringIO

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import call_command
from django.db import connection
from django.test import Client, TestCase
from django.test.utils import CaptureQueriesContext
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
        csrf_token = client.cookies[settings.CSRF_COOKIE_NAME].value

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
        csrf_token = client.cookies[settings.CSRF_COOKIE_NAME].value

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

    def test_login_com_csrf_expirado_redireciona_sem_autenticar(self):
        User.objects.create_user(username="usuario_csrf", password="123")
        client = Client(enforce_csrf_checks=True)
        client.get(reverse("login"))

        post_response = client.post(
            reverse("login"),
            data={
                "username": "usuario_csrf",
                "password": "123",
                "csrfmiddlewaretoken": "token_antigo_invalido",
            },
        )
        self.assertRedirects(post_response, reverse("login"))
        self.assertNotIn("_auth_user_id", client.session)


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

        # Segundo PEI para o mesmo estudante e período deve ser rejeitado
        resp_dup = self.client.post(reverse("aee:pei_create"), data=payload)
        self.assertEqual(resp_dup.status_code, 200)
        self.assertIn("periodo", resp_dup.context["form"].errors)
        self.assertEqual(
            PEI.objects.filter(estudante=self.estudante, periodo="2026.2").count(), 1
        )

    def test_fluxo_completo_envio_devolucao_com_justificativa_reenvio_aprovacao_e_historico(self):
        pei = self._criar_pei()

        # 1. Equipe envia Rascunho -> Em análise
        self.client.force_login(self.aee_user)
        resp = self.client.post(
            reverse("aee:pei_enviar_analise", kwargs={"pk": pei.pk})
        )
        self.assertRedirects(resp, reverse("aee:pei_detail", kwargs={"pk": pei.pk}))
        pei.refresh_from_db()
        self.assertEqual(pei.situacao, SituacaoPEI.EM_ANALISE)

        # 2. Coordenação devolve Em análise -> Devolvido (com justificativa)
        self.client.force_login(self.coord_user)
        resp = self.client.post(
            reverse("aee:pei_devolver", kwargs={"pk": pei.pk}),
            data={"justificativa": "Detalhar melhor as adaptações avaliativas."},
        )
        self.assertRedirects(resp, reverse("aee:pei_detail", kwargs={"pk": pei.pk}))
        pei.refresh_from_db()
        self.assertEqual(pei.situacao, SituacaoPEI.DEVOLVIDO)

        # 3. Equipe edita PEI devolvido e reenvia Devolvido -> Em análise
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

        # 4. Coordenação aprova Em análise -> Aprovado
        self.client.force_login(self.coord_user)
        resp_aprov = self.client.post(
            reverse("aee:pei_aprovar", kwargs={"pk": pei.pk})
        )
        self.assertRedirects(resp_aprov, reverse("aee:pei_detail", kwargs={"pk": pei.pk}))
        pei.refresh_from_db()
        self.assertEqual(pei.situacao, SituacaoPEI.APROVADO)

        # Verifica histórico completo de todas as 4 transições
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

        # Equipe AEE não pode aprovar nem devolver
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

        # Coordenação não pode criar, editar, enviar para análise nem gerar nova versão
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

        # Docente não pode acessar nenhuma rota do fluxo do PEI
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

        # Nenhuma situação foi alterada e nenhum histórico foi criado
        pei_rascunho.refresh_from_db()
        pei_analise.refresh_from_db()
        self.assertEqual(pei_rascunho.situacao, SituacaoPEI.RASCUNHO)
        self.assertEqual(pei_analise.situacao, SituacaoPEI.EM_ANALISE)
        self.assertEqual(HistoricoPEI.objects.count(), 0)

    def test_transicoes_invalidas_sao_recusadas_mesmo_em_requisicao_direta(self):
        pei_rascunho = self._criar_pei(periodo="2026.1", situacao=SituacaoPEI.RASCUNHO)
        pei_aprovado = self._criar_pei(periodo="2026.2", situacao=SituacaoPEI.APROVADO)
        pei_analise = self._criar_pei(periodo="2026.3", situacao=SituacaoPEI.EM_ANALISE)

        # Coordenação não pode aprovar ou devolver PEI que está em Rascunho ou Aprovado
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

        # Equipe não pode reenviar PEI já Em análise ou Aprovado, nem gerar nova versão de Rascunho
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

        # Ação nova versão cria rascunho v2 e preserva v1 aprovada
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

        # Não permite duplicar nova versão enquanto v2 já existe
        resp_dup = self.client.post(
            reverse("aee:pei_nova_versao", kwargs={"pk": pei_v1.pk})
        )
        self.assertEqual(resp_dup.status_code, 400)
        self.assertEqual(
            PEI.objects.filter(estudante=self.estudante, periodo="2026.2").count(), 2
        )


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

        # Docente vinculado vê orientação pedagógica e NÃO vê sigilo nem no HTML
        self.client.force_login(self.prof1)
        resp_docente = self.client.get(detail_url)
        self.assertEqual(resp_docente.status_code, 200)
        self.assertContains(
            resp_docente, "Permitir entrega de atividades em formato oral."
        )
        self.assertNotContains(resp_docente, "SEGREDO_CLINICO_SIGILOSO_12345")
        self.assertNotContains(resp_docente, "Observação sigilosa")

        # Equipe AEE e Coordenação AEE veem ambos
        for usuario_aee in (self.aee_user, self.coord_user):
            self.client.force_login(usuario_aee)
            resp_aee = self.client.get(detail_url)
            self.assertEqual(resp_aee.status_code, 200)
            self.assertContains(
                resp_aee, "Permitir entrega de atividades em formato oral."
            )
            self.assertContains(resp_aee, "SEGREDO_CLINICO_SIGILOSO_12345")

    def test_docente_nao_vinculado_recebe_403_ou_404_mesmo_digitando_url(self):
        # prof1 tenta acessar estudante vinculado apenas a prof2
        self.client.force_login(self.prof1)
        resp_outro = self.client.get(
            reverse("aee:estudante_detail", kwargs={"pk": self.estudante_prof2.pk})
        )
        self.assertIn(resp_outro.status_code, (403, 404))
        self.assertEqual(resp_outro.status_code, 403)

        # prof1 acessando id inexistente recebe 404
        resp_inexistente = self.client.get(
            reverse("aee:estudante_detail", kwargs={"pk": 999999})
        )
        self.assertEqual(resp_inexistente.status_code, 404)

        # Usuário sem grupo também recebe 403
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

        # Anônimo redireciona para login
        resp_anon = self.client.get(url)
        self.assertEqual(resp_anon.status_code, 302)
        self.assertIn(reverse("login"), resp_anon["Location"])

        # Equipe AEE e Coordenação AEE acessam com sucesso
        for permitido in (self.aee_user, self.coord_user):
            self.client.force_login(permitido)
            self.assertEqual(self.client.get(url).status_code, 200)

        # Docente e usuário sem grupo recebem 403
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

        # Adiciona 10 novos estudantes ativos com acompanhamentos e PEIs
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
