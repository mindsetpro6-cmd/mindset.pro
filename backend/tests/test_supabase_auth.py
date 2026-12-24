import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

from backend.auth_service import (
    ContaSocialSemPerfil,
    EmailNaoConfirmado,
    ErroAutenticacao,
    _dados_sessao,
    iniciar_sessao_social,
    obter_utilizador_por_token,
)


class SupabaseAuthTests(unittest.TestCase):
    def test_login_social_reutiliza_sessao_supabase_para_perfil_existente(self):
        resposta = SimpleNamespace(user=SimpleNamespace(id="uuid-aluno"), session=object())
        auth = SimpleNamespace(sign_in_with_id_token=lambda credentials: resposta)
        perfil = {"id": "uuid-aluno", "email": "aluno@gmail.com", "ativo": True, "email_confirmado": True}
        sessao = {"status": "ok", "access_token": "access", "refresh_token": "refresh", "utilizador": perfil}
        with patch("backend.auth_service._cliente_auth", return_value=SimpleNamespace(auth=auth)), \
             patch("backend.auth_service._perfil_utilizador", return_value=perfil), \
             patch("backend.auth_service._dados_sessao", return_value=sessao):
            resultado = iniciar_sessao_social("google", "id-token", nonce="nonce")
        self.assertEqual(resultado["refresh_token"], "refresh")

    def test_novo_login_social_pede_perfil_escolar(self):
        resposta = SimpleNamespace(user=SimpleNamespace(id="uuid-novo"), session=object())
        auth = SimpleNamespace(sign_in_with_id_token=lambda credentials: resposta)
        with patch("backend.auth_service._cliente_auth", return_value=SimpleNamespace(auth=auth)), \
             patch("backend.auth_service._perfil_utilizador", side_effect=ErroAutenticacao("missing")):
            with self.assertRaises(ContaSocialSemPerfil):
                iniciar_sessao_social("google", "id-token")

    def test_novo_perfil_social_e_guardado_com_tipo_e_classe(self):
        utilizador = SimpleNamespace(id="uuid-novo", email="aluno@gmail.com", email_confirmed_at="agora",
                                     user_metadata={"name": "Aluno Novo"})
        resposta = SimpleNamespace(user=utilizador, session=object())
        auth = SimpleNamespace(sign_in_with_id_token=lambda credentials: resposta)
        table = SimpleNamespace(upsert=lambda *args, **kwargs: SimpleNamespace(execute=lambda: None))
        data_client = SimpleNamespace(table=lambda _name: table)
        sessao = {"status": "ok", "access_token": "access", "refresh_token": "refresh"}
        with patch("backend.auth_service._cliente_auth", return_value=SimpleNamespace(auth=auth)), \
             patch("backend.auth_service._perfil_utilizador", side_effect=ErroAutenticacao("missing")), \
             patch("backend.auth_service.obter_cliente_supabase", return_value=data_client), \
             patch("backend.auth_service._dados_sessao", return_value=sessao):
            resultado = iniciar_sessao_social("google", "id-token", tipo="ALUNO", classe="10ª classe")
        self.assertEqual(resultado["access_token"], "access")

    def test_novo_perfil_google_usa_confirmacao_da_identidade_validada(self):
        utilizador = SimpleNamespace(
            id="uuid-google",
            email="google@gmail.com",
            email_confirmed_at=None,
            identities=[SimpleNamespace(
                provider="google",
                identity_data={"email": "google@gmail.com", "email_verified": True},
            )],
            user_metadata={"name": "Google User"},
        )
        resposta = SimpleNamespace(user=utilizador, session=object())
        auth = SimpleNamespace(sign_in_with_id_token=lambda credentials: resposta)
        table = SimpleNamespace(upsert=lambda *args, **kwargs: SimpleNamespace(execute=lambda: None))
        data_client = SimpleNamespace(table=lambda _name: table)
        sessao = {"status": "ok", "access_token": "access", "refresh_token": "refresh"}
        with patch("backend.auth_service._cliente_auth", return_value=SimpleNamespace(auth=auth)), \
             patch("backend.auth_service._perfil_utilizador", side_effect=ErroAutenticacao("missing")), \
             patch("backend.auth_service.obter_cliente_supabase", return_value=data_client), \
             patch("backend.auth_service._dados_sessao", return_value=sessao):
            resultado = iniciar_sessao_social("google", "id-token", tipo="ALUNO", classe="10ª classe")
        self.assertEqual(resultado["access_token"], "access")

    def test_perfil_existente_passa_a_confirmado_com_provedor_validado(self):
        utilizador = SimpleNamespace(
            id="uuid-google",
            email="google@gmail.com",
            email_confirmed_at=None,
            app_metadata={"provider": "google"},
        )
        resposta = SimpleNamespace(user=utilizador, session=object())
        auth = SimpleNamespace(sign_in_with_id_token=lambda credentials: resposta)
        perfil_pendente = {"id": "uuid-google", "email": "google@gmail.com", "ativo": True,
                           "email_confirmado": False}
        perfil_confirmado = {**perfil_pendente, "email_confirmado": True}
        update = SimpleNamespace(eq=lambda *_args: SimpleNamespace(execute=lambda: None))
        table = SimpleNamespace(update=lambda _payload: update)
        data_client = SimpleNamespace(table=lambda _name: table)
        sessao = {"status": "ok", "access_token": "access", "refresh_token": "refresh"}
        with patch("backend.auth_service._cliente_auth", return_value=SimpleNamespace(auth=auth)), \
             patch("backend.auth_service._perfil_utilizador", side_effect=[perfil_pendente, perfil_confirmado]), \
             patch("backend.auth_service.obter_cliente_supabase", return_value=data_client), \
             patch("backend.auth_service._dados_sessao", return_value=sessao):
            resultado = iniciar_sessao_social("google", "id-token")
        self.assertEqual(resultado["access_token"], "access")

    def test_token_google_validado_nao_exige_timestamp_de_email_supabase(self):
        utilizador = SimpleNamespace(
            id="uuid-google",
            email="google@gmail.com",
            email_confirmed_at=None,
            identities=[SimpleNamespace(
                provider="google",
                identity_data={"email": "google@gmail.com", "email_verified": False},
            )],
        )
        resposta = SimpleNamespace(user=utilizador, session=object())
        auth = SimpleNamespace(sign_in_with_id_token=lambda credentials: resposta)
        table = SimpleNamespace(upsert=lambda *args, **kwargs: SimpleNamespace(execute=lambda: None))
        data_client = SimpleNamespace(table=lambda _name: table)
        sessao = {"status": "ok", "access_token": "access", "refresh_token": "refresh"}
        with patch("backend.auth_service._cliente_auth", return_value=SimpleNamespace(auth=auth)), \
             patch("backend.auth_service._perfil_utilizador", side_effect=ErroAutenticacao("missing")), \
             patch("backend.auth_service.obter_cliente_supabase", return_value=data_client), \
             patch("backend.auth_service._dados_sessao", return_value=sessao):
            resultado = iniciar_sessao_social("google", "id-token", tipo="ALUNO", classe="10ª classe")
        self.assertEqual(resultado["access_token"], "access")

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
