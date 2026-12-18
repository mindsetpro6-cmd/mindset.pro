import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

from backend.auth_service import (
    EmailNaoConfirmado,
    _dados_sessao,
    obter_utilizador_por_token,
)


class SupabaseAuthTests(unittest.TestCase):
    def test_sessao_supabase_devolve_tokens_e_perfil(self):
        perfil = {
            "id": "uuid-aluno",
            "nome": "Aluno",
            "email": "aluno@mindset.arcadosaber.mz",
            "tipo": "ALUNO",
            "classe": "10ª classe",
            "ativo": True,
            "email_confirmado": True,
        }
        resposta = SimpleNamespace(
            user=SimpleNamespace(id="uuid-aluno"),
            session=SimpleNamespace(
                access_token="access",
                refresh_token="refresh",
                expires_at=int(datetime.now(timezone.utc).timestamp()) + 3600,
            ),
        )

        with patch(
            "backend.auth_service._perfil_utilizador",
            return_value=perfil
        ):
            sessao = _dados_sessao(resposta)

        self.assertEqual(sessao["access_token"], "access")
        self.assertEqual(sessao["refresh_token"], "refresh")
        self.assertEqual(sessao["utilizador"]["tipo"], "ALUNO")

    def test_sessao_de_conta_nao_confirmada_e_rejeitada(self):
        perfil = {
            "id": "uuid-aluno",
            "nome": "Aluno",
            "email": "aluno@mindset.arcadosaber.mz",
            "tipo": "ALUNO",
            "ativo": True,
            "email_confirmado": False,
        }
        resposta = SimpleNamespace(
            user=SimpleNamespace(id="uuid-aluno"),
            session=SimpleNamespace(
                access_token="access",
                refresh_token="refresh",
                expires_at=1,
            ),
        )

        with patch(
            "backend.auth_service._perfil_utilizador",
            return_value=perfil
        ):
            with self.assertRaises(EmailNaoConfirmado):
                _dados_sessao(resposta)

    def test_token_valido_exige_email_confirmado_no_supabase(self):
        utilizador = SimpleNamespace(
            id="uuid-aluno",
            email_confirmed_at=None,
        )
        cliente = SimpleNamespace(
            auth=SimpleNamespace(
                get_user=lambda token: SimpleNamespace(user=utilizador)
            )
        )
        perfil = {
            "id": "uuid-aluno",
            "email": "aluno@mindset.arcadosaber.mz",
            "ativo": True,
            "email_confirmado": True,
        }
        with patch(
            "backend.auth_service._cliente_auth",
            return_value=cliente
        ), patch(
            "backend.auth_service._perfil_utilizador",
            return_value=perfil
        ):
            resultado = obter_utilizador_por_token("token")

        self.assertFalse(resultado["email_confirmado"])


if __name__ == "__main__":
    unittest.main()
