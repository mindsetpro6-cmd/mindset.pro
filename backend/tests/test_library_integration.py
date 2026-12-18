import unittest
from unittest.mock import patch

from fastapi import HTTPException

from backend.biblioteca_routes import listar_materiais, utilizador_autenticado


class BibliotecaAuthorizationTests(unittest.TestCase):
    def test_sessao_ausente_e_rejeitada(self):
        with self.assertRaises(HTTPException) as contexto:
            utilizador_autenticado(None)

        self.assertEqual(contexto.exception.status_code, 401)

    def test_lista_de_materiais_requer_sessao(self):
        with self.assertRaises(HTTPException) as contexto:
            listar_materiais(authorization=None)

        self.assertEqual(contexto.exception.status_code, 401)

    def test_sessao_confirmada_e_aceite(self):
        sessao = {
            "ativo": True,
            "email_confirmado": True,
            "tipo": "PROFESSOR",
            "email": "professor@mindset.arcadosaber.mz",
        }
        with patch(
            "backend.biblioteca_routes.obter_utilizador_por_token",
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
            "ativo": True,
            "email_confirmado": True,
            "tipo": "ALUNO",
            "email": "aluno@example.com",
        }
        with patch(
            "backend.biblioteca_routes.obter_utilizador_por_token",
            return_value=sessao
        ):
            with self.assertRaises(HTTPException) as contexto:
                utilizador_autenticado("Bearer token-valido")

        self.assertEqual(contexto.exception.status_code, 403)

    def test_email_escolar_confirmado_e_aceite(self):
        sessao = {
            "ativo": True,
            "email_confirmado": True,
            "tipo": "ALUNO",
            "email": "aluno@mindset.arcadosaber.mz",
        }
        with patch(
            "backend.biblioteca_routes.obter_utilizador_por_token",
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
