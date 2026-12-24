from datetime import datetime, timedelta, timezone
import hashlib
import secrets

from supabase import create_client

from backend.supabase_client import obter_cliente_supabase


class ErroAutenticacao(Exception):
    pass


class ContaJaExiste(ErroAutenticacao):
    pass


class EmailNaoConfirmado(ErroAutenticacao):
    pass


def _cliente_auth():
    import os

    url = os.getenv("SUPABASE_URL")
    chave = os.getenv("SUPABASE_SERVICE_ROLE_KEY")
    if not url or not chave:
        raise RuntimeError("As variáveis do Supabase não estão configuradas.")
    return create_client(url, chave)


def _obter_utilizador_auth(resposta):
    utilizador = getattr(resposta, "user", None)
    if utilizador is None:
        utilizador = resposta
    if not getattr(utilizador, "id", None):
        raise ErroAutenticacao("O Supabase não devolveu a conta autenticada.")
    return utilizador


def _email_confirmado_social(utilizador, provider):
    if getattr(utilizador, "email_confirmed_at", None):
        return True

    email = str(getattr(utilizador, "email", "") or "").strip().lower()
    app_metadata = getattr(utilizador, "app_metadata", None) or {}
    if isinstance(utilizador, dict):
        app_metadata = utilizador.get("app_metadata", app_metadata) or {}
    if email and isinstance(app_metadata, dict):
        if str(app_metadata.get("provider") or "").lower() == provider.lower():
            return True

    identities = getattr(utilizador, "identities", None) or []
    for identity in identities:
        identidade_provider = getattr(identity, "provider", None)
        identity_data = getattr(identity, "identity_data", None)
        if isinstance(identity, dict):
            identidade_provider = identity.get("provider", identidade_provider)
            identity_data = identity.get("identity_data", identity_data)
        if not isinstance(identity_data, dict):
            continue
        if str(identidade_provider or "").lower() != provider.lower():
            continue
        email_identidade = str(identity_data.get("email", "") or "").strip().lower()
        email_verificado = identity_data.get("email_verified")
        if email and email_identidade == email and (
            email_verificado is True or str(email_verificado).lower() == "true"
        ):
            return True
    return False


def _perfil_utilizador(id_utilizador):
    resposta = (
        obter_cliente_supabase()
        .table("mindset_perfis")
        .select("id,nome,email,tipo,classe,ativo,email_confirmado,criado_em")
        .eq("id", id_utilizador)
        .limit(1)
        .execute()
    )
    perfis = resposta.data or []
    if not perfis:
        raise ErroAutenticacao("O perfil da conta não foi encontrado.")
    return perfis[0]


def criar_conta(nome, email, password, tipo, classe):
    cliente = _cliente_auth()
    try:
        resposta = cliente.auth.admin.create_user({
            "email": email,
            "password": password,
            "email_confirm": False,
            "user_metadata": {
                "name": nome,
                "tipo": tipo,
                "classe": classe,
            },
        })
    except Exception as erro:
        codigo = str(getattr(erro, "code", "") or "").lower()
        mensagem = str(erro).lower()
        if codigo in {"email_exists", "user_already_exists"} or (
            "already registered" in mensagem
            or "already been registered" in mensagem
            or "user already exists" in mensagem
        ):
            raise ContaJaExiste from erro
        raise

    utilizador = _obter_utilizador_auth(resposta)
    cliente_dados = obter_cliente_supabase()
    token = secrets.token_urlsafe(32)
    hash_token = hashlib.sha256(token.encode("utf-8")).hexdigest()

    try:
        cliente_dados.table("mindset_perfis").upsert(
            {
                "id": utilizador.id,
                "nome": nome,
                "email": email,
                "tipo": tipo,
                "classe": classe,
                "ativo": True,
                "email_confirmado": False,
            },
            on_conflict="id",
        ).execute()
        cliente_dados.table("mindset_verificacoes_email").insert({
            "token_hash": hash_token,
            "utilizador_id": utilizador.id,
            "expira_em": (
                (datetime.now(timezone.utc) + timedelta(hours=24))
                .replace(microsecond=0)
                .isoformat()
            ),
        }).execute()
    except Exception:
        try:
            cliente.auth.admin.delete_user(utilizador.id)
        except Exception as erro_eliminar:
            print(
                "Erro ao limpar conta incompleta:",
                type(erro_eliminar).__name__,
                str(erro_eliminar)[:300],
            )
        raise

    return token, utilizador.id


def apagar_conta(id_utilizador):
    _cliente_auth().auth.admin.delete_user(id_utilizador)


def confirmar_conta(token):
    hash_token = hashlib.sha256(token.encode("utf-8")).hexdigest()
    cliente_dados = obter_cliente_supabase()
    resposta = (
        cliente_dados.table("mindset_verificacoes_email")
        .select("utilizador_id,expira_em")
        .eq("token_hash", hash_token)
        .limit(1)
        .execute()
    )
    verificacoes = resposta.data or []
    if not verificacoes:
        return None

    verificacao = verificacoes[0]
    expiracao = datetime.fromisoformat(
        str(verificacao["expira_em"]).replace("Z", "+00:00")
    )
    if expiracao.tzinfo is None:
        expiracao = expiracao.replace(tzinfo=timezone.utc)
    if expiracao <= datetime.now(timezone.utc):
        cliente_dados.table("mindset_verificacoes_email").delete().eq(
            "token_hash", hash_token
        ).execute()
        return None

    id_utilizador = verificacao["utilizador_id"]
    _cliente_auth().auth.admin.update_user_by_id(
        id_utilizador,
        {"email_confirm": True},
    )
    cliente_dados.table("mindset_perfis").update(
        {"email_confirmado": True}
    ).eq("id", id_utilizador).execute()
    cliente_dados.table("mindset_verificacoes_email").delete().eq(
        "token_hash", hash_token
    ).execute()
    return _perfil_utilizador(id_utilizador)


def _dados_sessao(resposta):
    sessao = getattr(resposta, "session", None)
    if not sessao or not getattr(sessao, "access_token", None):
        raise ErroAutenticacao("O Supabase não devolveu uma sessão.")
    utilizador = _obter_utilizador_auth(resposta)
    perfil = _perfil_utilizador(utilizador.id)
    if not perfil.get("ativo"):
        raise ErroAutenticacao("A conta está desativada.")
    if not perfil.get("email_confirmado"):
        raise EmailNaoConfirmado

    expira_em = getattr(sessao, "expires_at", None)
    if expira_em:
        expira_em = datetime.fromtimestamp(
            int(expira_em), timezone.utc
        ).isoformat()

    return {
        "status": "ok",
        "access_token": sessao.access_token,
        "refresh_token": sessao.refresh_token,
        "token_type": "bearer",
        "expires_at": expira_em,
        "utilizador": perfil,
    }


def iniciar_sessao(email, password):
    try:
        resposta = _cliente_auth().auth.sign_in_with_password({
            "email": email,
            "password": password,
        })
    except Exception as erro:
        codigo = str(getattr(erro, "code", "") or "").lower()
        mensagem = str(erro).lower()
        if codigo in {"email_not_confirmed", "email_not_verified"} or (
            "email not confirmed" in mensagem
            or "email not verified" in mensagem
        ):
            raise EmailNaoConfirmado from erro
        raise ErroAutenticacao("Email, senha ou conta inválida.") from erro
    return _dados_sessao(resposta)


def iniciar_sessao_social(provider, id_token, nonce=None, nome=None, tipo=None, classe=None):
    """Exchange a provider ID token for the same Supabase-backed app session."""
    credentials = {"provider": provider, "token": id_token}
    if nonce:
        credentials["nonce"] = nonce
    try:
        resposta = _cliente_auth().auth.sign_in_with_id_token(credentials)
    except Exception as erro:
        raise ErroAutenticacao("Não foi possível validar a conta Google/Apple.") from erro

    utilizador = _obter_utilizador_auth(resposta)
    try:
        perfil = _perfil_utilizador(utilizador.id)
    except ErroAutenticacao:
        perfil = None

    email_social_confirmado = _email_confirmado_social(utilizador, provider)
    if perfil and not perfil.get("email_confirmado") and email_social_confirmado:
        obter_cliente_supabase().table("mindset_perfis").update({
            "email_confirmado": True,
        }).eq("id", utilizador.id).execute()
        perfil = _perfil_utilizador(utilizador.id)

    if perfil is None:
        if not tipo or not classe:
            raise ContaSocialSemPerfil
        metadata = getattr(utilizador, "user_metadata", None) or {}
        email = getattr(utilizador, "email", None)
        if not email:
            raise ErroAutenticacao("O provedor não devolveu um email para esta conta.")
        nome_perfil = (nome or metadata.get("name") or metadata.get("full_name") or email.split("@")[0]).strip()
        if len(nome_perfil) < 2:
            nome_perfil = email.split("@")[0]
        if not email_social_confirmado:
            raise EmailNaoConfirmado
        obter_cliente_supabase().table("mindset_perfis").upsert({
            "id": utilizador.id,
            "nome": nome_perfil[:100],
            "email": email.strip().lower(),
            "tipo": tipo,
            "classe": classe,
            "ativo": True,
            "email_confirmado": True,
        }, on_conflict="id").execute()

    return _dados_sessao(resposta)


class ContaSocialSemPerfil(ErroAutenticacao):
    pass


def renovar_sessao(refresh_token):
    try:
        resposta = _cliente_auth().auth.refresh_session(refresh_token)
    except Exception as erro:
        raise ErroAutenticacao("A sessão expirou. Inicia sessão novamente.") from erro
    return _dados_sessao(resposta)


def obter_utilizador_por_token(token):
    try:
        resposta = _cliente_auth().auth.get_user(token)
    except Exception as erro:
        raise ErroAutenticacao("Sessão inválida ou expirada.") from erro
    utilizador = _obter_utilizador_auth(resposta)
    perfil = _perfil_utilizador(utilizador.id)
    if not perfil.get("ativo"):
        raise ErroAutenticacao("A conta está desativada.")
    perfil["email_confirmado"] = bool(
        perfil.get("email_confirmado")
        and getattr(utilizador, "email_confirmed_at", None)
    )
    return perfil


def terminar_sessao(token):
    try:
        _cliente_auth().auth.admin.sign_out(token, scope="local")
    except Exception as erro:
        raise ErroAutenticacao("Não foi possível terminar esta sessão.") from erro


def listar_alunos_confirmados():
    resposta = (
        obter_cliente_supabase()
        .table("mindset_perfis")
        .select("email")
        .eq("ativo", True)
        .eq("email_confirmado", True)
        .in_("tipo", ["ALUNO", "ALUNO DA COMISSÃO"])
        .like("email", "%@mindset.arcadosaber.mz")
        .execute()
    )
    return [
        str(perfil["email"]).strip().lower()
        for perfil in (resposta.data or [])
        if perfil.get("email")
    ]
