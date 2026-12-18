import os
from pathlib import Path
from html import escape

from fastapi import FastAPI, HTTPException, Header
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, EmailStr, Field
from google import genai

from backend.supabase_client import obter_cliente_supabase
from backend.auth_service import (
    ContaJaExiste,
    EmailNaoConfirmado,
    ErroAutenticacao,
    apagar_conta,
    confirmar_conta,
    criar_conta,
    iniciar_sessao,
    obter_utilizador_por_token,
    renovar_sessao,
    terminar_sessao,
)

# NOVO: rotas da Biblioteca
from backend.biblioteca_routes import router as biblioteca_router


# ============================================================
# MINDSET PRO API
# ============================================================

app = FastAPI(
    title="MINDSET PRO API",
    description="API oficial do MINDSET PRO",
    version="1.3.0",
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


# ============================================================
# REGISTAR ROTAS DA BIBLIOTECA
# ============================================================

app.include_router(biblioteca_router)


# ============================================================
# CONFIGURAÇÕES
# ============================================================

BASE_DIR = Path(__file__).resolve().parent

LOGO_PATH = BASE_DIR.parent / "assets" / "logo.jpeg"

VERIFY_BASE_URL = os.getenv(
    "VERIFY_BASE_URL",
    "https://mindset-pro.onrender.com/verify-email",
)

RESEND_API_KEY = os.getenv("RESEND_API_KEY")

RESEND_FROM_EMAIL = os.getenv(
    "RESEND_FROM_EMAIL",
    "MINDSET PRO <onboarding@resend.dev>",
)


# ============================================================
# MODELOS
# ============================================================

class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=10000)


class ChatResponse(BaseModel):
    response: str


class RegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)
    tipo: str = "ALUNO"
    classe: str | None = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=1, max_length=4096)


# ============================================================
# GEMINI
# ============================================================

def get_client():
    api_key = os.getenv("GEMINI_API_KEY")

    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY não configurada no servidor."
        )

    return genai.Client(api_key=api_key)


# ============================================================
# RESEND — EMAIL DE BOAS-VINDAS
# ============================================================

def enviar_email_boas_vindas(nome, email, token):

    if not RESEND_API_KEY:
        raise RuntimeError(
            "RESEND_API_KEY não configurada."
        )

    if not LOGO_PATH.exists():
        raise RuntimeError(
            f"Logo não encontrado: {LOGO_PATH}"
        )

    import resend

    resend.api_key = RESEND_API_KEY

    confirm_url = f"{VERIFY_BASE_URL}?token={token}"

    nome_html = escape(nome)

    texto = f"""
Olá, {nome}!

Bem-vindo ao MINDSET PRO.

Para confirmar o teu endereço de email, abre:
{confirm_url}

Aprender sem limites. Evoluir sem fronteiras.

Kensanny e a sua equipa
MINDSET PRO
""".strip()

    html = f"""
<!DOCTYPE html>
<html lang="pt">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
</head>

<body style="
    margin:0;
    padding:25px 10px;
    background:#07111F;
    color:#ffffff;
    font-family:Arial,sans-serif;
">

<table width="100%" cellpadding="0" cellspacing="0">
<tr>
<td align="center">

<table width="100%" cellpadding="0" cellspacing="0"
style="
    max-width:600px;
    background:#101D2E;
    border-radius:18px;
">

<tr>
<td align="center" style="padding:30px 20px;">

<h1 style="color:#ffffff;">MINDSET PRO</h1>

<p style="color:#A8B3C2;">
Aprender sem limites. Evoluir sem fronteiras.
</p>

</td>
</tr>

<tr>
<td style="padding:25px 30px 35px;">

<h2 style="color:#20D67A;">
Bem-vindo ao MINDSET PRO!
</h2>

<p>Olá, <strong>{nome_html}</strong>.</p>

<p>
A tua conta foi criada. O MINDSET PRO ajuda-te a estudar,
compreender matérias, praticar exercícios e esclarecer dúvidas.
</p>

<p>
Confirma o teu endereço de email através do botão abaixo:
</p>

<p style="text-align:center;margin:30px 0;">

<a href="{confirm_url}"
style="
    display:inline-block;
    background:#20D67A;
    color:#07111F;
    text-decoration:none;
    padding:15px 25px;
    border-radius:9px;
    font-weight:bold;
">
CONFIRMAR A MINHA CONTA
</a>

</p>

<p style="color:#A8B3C2;font-size:13px;">
Se não criaste esta conta, ignora esta mensagem.
</p>

<p style="margin-top:30px;">
Com os melhores cumprimentos,<br>
<strong>Kensanny e a sua equipa</strong><br>
MINDSET PRO
</p>

</td>
</tr>

</table>
</td>
</tr>
</table>

</body>
</html>
"""

    with open(LOGO_PATH, "rb") as arquivo:
        imagem = base64.b64encode(
            arquivo.read()
        ).decode("utf-8")

    resposta = resend.Emails.send({
        "from": RESEND_FROM_EMAIL,
        "to": [email],
        "subject": "Bem-vindo ao MINDSET PRO",
        "text": texto,
        "html": html,
        "attachments": [
            {
                "filename": "logo.jpeg",
                "content": imagem,
                "content_id": "logo_mindset",
            }
        ],
    })

    print("Email enviado:", resposta)


# ============================================================
# ROTAS PRINCIPAIS
# ============================================================

@app.get("/")
def root():
    return {
        "status": "online",
        "service": "MINDSET PRO API",
        "version": app.version,
    }


@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "MINDSET PRO API",
        "version": app.version,
    }


# ============================================================
# SUPABASE — TESTAR A LIGAÇÃO
# ============================================================

@app.get("/health/supabase")
def health_supabase():

    try:
        cliente = obter_cliente_supabase()

        buckets = cliente.storage.list_buckets()
        for tabela in (
            "mindset_perfis",
            "mindset_verificacoes_email",
        ):
            cliente.table(tabela).select("*", count="exact").limit(0).execute()

        return {
            "status": "ok",
            "supabase": "conectado",
            "storage": "acessível",
            "buckets": len(buckets),
            "autenticacao": "persistente",
        }

    except Exception as erro:

        print(
            "ERRO SUPABASE:",
            type(erro).__name__,
            str(erro)[:300],
        )

        raise HTTPException(
            status_code=503,
            detail="Falha na ligação ao Supabase.",
        )


# ============================================================
# RESEND — TESTAR AUTENTICAÇÃO
# ============================================================

@app.get("/debug/resend")
def debug_resend():

    try:
        import resend

        if not RESEND_API_KEY:
            raise RuntimeError(
                "RESEND_API_KEY não configurada."
            )

        resend.api_key = RESEND_API_KEY

        resend.ApiKeys.list()

        return {
            "status": "ok",
            "resend": "conectado",
        }

    except Exception as erro:

        print(
            "ERRO RESEND:",
            type(erro).__name__,
            str(erro)[:300],
        )

        raise HTTPException(
            status_code=503,
            detail="Não foi possível verificar o Resend.",
        )


# ============================================================
# REGISTO
# ============================================================

@app.post("/register")
def register(request: RegisterRequest):

    nome = request.name.strip()
    email = str(request.email).strip().lower()
    password = request.password
    tipo = request.tipo.strip().upper()

    classe = (
        request.classe.strip()
        if request.classe
        else None
    )

    tipos_permitidos = {
        "ALUNO",
        "ALUNO DA COMISSÃO",
    }

    if tipo not in tipos_permitidos:
        raise HTTPException(
            status_code=400,
            detail="Tipo de conta inválido.",
        )

    if not classe:
        raise HTTPException(
            status_code=400,
            detail="A classe é obrigatória.",
        )

    if len(nome) < 2:
        raise HTTPException(
            status_code=400,
            detail="Nome inválido.",
        )

    if len(password) < 6:
        raise HTTPException(
            status_code=400,
            detail="A senha deve ter pelo menos 6 caracteres.",
        )

    id_utilizador = None
    try:
        token, id_utilizador = criar_conta(
            nome=nome,
            email=email,
            password=password,
            tipo=tipo,
            classe=classe,
        )
        enviar_email_boas_vindas(
            nome,
            email,
            token,
        )

    except Exception as erro:
        if isinstance(erro, ContaJaExiste):
            raise HTTPException(
                status_code=409,
                detail="Este email já está registado.",
            ) from erro
        if id_utilizador:
            try:
                apagar_conta(id_utilizador)
            except Exception as erro_eliminar:
                print(
                    "ERRO AO ELIMINAR REGISTO INCOMPLETO:",
                    type(erro_eliminar).__name__,
                    str(erro_eliminar)[:300],
                )

        print(
            "ERRO REGISTO/EMAIL:",
            type(erro).__name__,
            str(erro)[:300],
        )

        raise HTTPException(
            status_code=503,
            detail="Não foi possível concluir o registo. Tenta novamente mais tarde.",
        ) from erro

    return {
        "status": "ok",
        "message": "Conta criada. Verifica o teu email.",
        "email": email,
    }


# ============================================================
# CONFIRMAÇÃO DE EMAIL
# ============================================================

@app.get("/verify-email")
def verify_email(token: str):
    try:
        utilizador = confirmar_conta(token)
    except Exception as erro:
        print(
            "ERRO CONFIRMAÇÃO EMAIL:",
            type(erro).__name__,
            str(erro)[:300],
        )
        raise HTTPException(
            status_code=503,
            detail="Não foi possível confirmar o email neste momento.",
        ) from erro

    if not utilizador:
        raise HTTPException(
            status_code=400,
            detail="Link inválido ou expirado.",
        )

    return {
        "status": "confirmed",
        "message": "Email confirmado com sucesso.",
        "email": utilizador["email"],
    }


def obter_utilizador_autenticado(authorization: str | None):
    if not authorization:
        raise HTTPException(
            status_code=401,
            detail="Sessão de utilizador necessária.",
        )

    esquema, _, token = authorization.partition(" ")
    if esquema.lower() != "bearer" or not token:
        raise HTTPException(
            status_code=401,
            detail="Token de acesso inválido.",
        )

    try:
        utilizador = obter_utilizador_por_token(token.strip())
    except ErroAutenticacao as erro:
        raise HTTPException(
            status_code=401,
            detail=str(erro),
        ) from erro
    except Exception as erro:
        print(
            "ERRO AO VALIDAR SESSÃO:",
            type(erro).__name__,
            str(erro)[:300],
        )
        raise HTTPException(
            status_code=503,
            detail="Não foi possível validar a sessão.",
        ) from erro

    if not utilizador["email_confirmado"]:
        raise HTTPException(
            status_code=403,
            detail="Confirma primeiro o teu email.",
        )

    return utilizador


@app.post("/login")
def login(request: LoginRequest):
    email = str(request.email).strip().lower()
    try:
        return iniciar_sessao(email, request.password)
    except EmailNaoConfirmado as erro:
        raise HTTPException(
            status_code=403,
            detail="Confirma primeiro o teu email.",
        ) from erro
    except ErroAutenticacao as erro:
        raise HTTPException(
            status_code=401,
            detail=str(erro),
        ) from erro
    except Exception as erro:
        print(
            "ERRO DE LOGIN:",
            type(erro).__name__,
            str(erro)[:300],
        )
        raise HTTPException(
            status_code=503,
            detail="Não foi possível iniciar sessão.",
        ) from erro


@app.post("/refresh")
def refresh(request: RefreshRequest):
    try:
        return renovar_sessao(request.refresh_token)
    except EmailNaoConfirmado as erro:
        raise HTTPException(
            status_code=403,
            detail="Confirma primeiro o teu email.",
        ) from erro
    except ErroAutenticacao as erro:
        raise HTTPException(
            status_code=401,
            detail=str(erro),
        ) from erro
    except Exception as erro:
        print(
            "ERRO AO RENOVAR SESSÃO:",
            type(erro).__name__,
            str(erro)[:300],
        )
        raise HTTPException(
            status_code=503,
            detail="Não foi possível renovar a sessão.",
        ) from erro


@app.post("/logout")
def logout(authorization: str | None = Header(default=None)):
    if not authorization:
        raise HTTPException(status_code=401, detail="Sessão necessária.")

    esquema, _, token = authorization.partition(" ")
    if esquema.lower() != "bearer" or not token:
        raise HTTPException(status_code=401, detail="Token inválido.")

    obter_utilizador_autenticado(authorization)
    try:
        terminar_sessao(token.strip())
    except ErroAutenticacao as erro:
        raise HTTPException(status_code=503, detail=str(erro)) from erro
    return {"status": "ok"}


@app.get("/me")
def me(authorization: str | None = Header(default=None)):
    return {
        "utilizador": obter_utilizador_autenticado(authorization),
    }


# ============================================================
# MINDSET AI — GEMINI
# ============================================================

@app.post("/chat", response_model=ChatResponse)
def chat(request: ChatRequest):

    mensagem = request.message.strip()

    if not mensagem:
        raise HTTPException(
            status_code=400,
            detail="Mensagem vazia.",
        )

    try:
        client = get_client()

        response = client.models.generate_content(
            model=os.getenv(
                "GEMINI_MODEL",
                "gemini-3.7-flash",
            ),
            contents=(
                "Tu és o MINDSET AI, o assistente inteligente "
                "do MINDSET PRO. "
                "Responde em português de forma clara, útil e natural. "
                "Explica as matérias escolares passo a passo, "
                "apresenta exemplos e ajuda o estudante a aprender. "
                "Não inventes informações quando não tiveres certeza."
                "\n\n"
                f"Utilizador: {mensagem}"
            ),
        )

        texto = getattr(response, "text", None)

        if not texto or not texto.strip():
            raise RuntimeError(
                "O Gemini não retornou texto."
            )

        return ChatResponse(
            response=texto.strip(),
        )

    except Exception as erro:

        print(
            "ERRO GEMINI:",
            type(erro).__name__,
            str(erro)[:300],
        )

        raise HTTPException(
            status_code=502,
            detail="Não foi possível obter uma resposta da IA.",
        )
