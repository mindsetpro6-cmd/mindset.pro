import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException

from backend import database
from backend.biblioteca_routes import utilizador_autenticado


class DatabaseSessionTests(unittest.TestCase):
    def test_criar_sessao_valida_utilizador_confirmado(self):
        with tempfile.TemporaryDirectory() as pasta:
            database.DATABASE_FILE = Path(pasta) / "mindset.db"
            usuario_id = database.criar_utilizador(
                nome="Aluno Teste",
                email="aluno@escola.mz",
                password="segredo123",
                tipo="ALUNO",
                classe="10",
                email_confirmado=True,
            )
            expira = (
                datetime.now(timezone.utc) + timedelta(hours=1)
            ).isoformat()
            database.criar_sessao(usuario_id, "token-teste", expira)

            sessao = database.obter_sessao("token-teste")

            self.assertIsNotNone(sessao)
            self.assertEqual(sessao["email"], "aluno@escola.mz")
            self.assertTrue(sessao["email_confirmado"])


class BibliotecaAuthorizationTests(unittest.TestCase):
    def test_sessao_ausente_e_rejeitada(self):
        with self.assertRaises(HTTPException) as contexto:
            utilizador_autenticado(None)

        self.assertEqual(contexto.exception.status_code, 401)

    def test_sessao_expirada_e_rejeitada(self):
        sessao_expirada = {
            "ativo": 1,
            "email_confirmado": 1,
            "expira_em": (
                datetime.now(timezone.utc) - timedelta(hours=1)
            ).isoformat(),
        }
        with patch(
            "backend.biblioteca_routes.obter_sessao",
            return_value=sessao_expirada
        ):
            with self.assertRaises(HTTPException) as contexto:
                utilizador_autenticado("Bearer token-expirado")

        self.assertEqual(contexto.exception.status_code, 401)

    def test_sessao_confirmada_e_aceite(self):
        sessao = {
            "ativo": 1,
            "email_confirmado": 1,
            "expira_em": (
                datetime.now(timezone.utc) + timedelta(hours=1)
            ).isoformat(),
            "tipo": "PROFESSOR",
            "email": "professor@mindset.arcadosaber.mz",
        }
        with patch(
            "backend.biblioteca_routes.obter_sessao",
            return_value=sessao
        ):
            resultado = utilizador_autenticado(
                "Bearer token-valido"
            )

        self.assertEqual(
            resultado["email"],
            "professor@mindset.arcadosaber.mz"
        )

    def test_email_fora_do_dominio_escolar_e_rejeitado(self):
        sessao = {
            "ativo": 1,
            "email_confirmado": 1,
            "expira_em": (
                datetime.now(timezone.utc) + timedelta(hours=1)
            ).isoformat(),
            "tipo": "ALUNO",
            "email": "aluno@example.com",
        }
        with patch(
            "backend.biblioteca_routes.obter_sessao",
            return_value=sessao
        ):
            with self.assertRaises(HTTPException) as contexto:
                utilizador_autenticado("Bearer token-valido")

        self.assertEqual(contexto.exception.status_code, 403)

    def test_email_escolar_confirmado_e_aceite(self):
        sessao = {
            "ativo": 1,
            "email_confirmado": 1,
            "expira_em": (
                datetime.now(timezone.utc) + timedelta(hours=1)
            ).isoformat(),
            "tipo": "ALUNO",
            "email": "aluno@mindset.arcadosaber.mz",
        }
        with patch(
            "backend.biblioteca_routes.obter_sessao",
            return_value=sessao
        ):
            resultado = utilizador_autenticado(
                "Bearer token-valido"
            )

        self.assertEqual(
            resultado["email"],
            "aluno@mindset.arcadosaber.mz"
        )


if __name__ == "__main__":
    unittest.main()
