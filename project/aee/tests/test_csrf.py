from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import Client, TestCase
from django.urls import reverse

User = get_user_model()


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
