from datetime import datetime, timezone
from io import BytesIO
import os
import uuid

from fastapi import APIRouter, HTTPException, Query, Header, UploadFile, File, Form
from pypdf import PdfReader

from backend.supabase_client import obter_cliente_supabase
from backend.auth_service import (
    ErroAutenticacao,
    listar_alunos_confirmados,
    obter_utilizador_por_token,
)

router = APIRouter(
    prefix="/biblioteca",
    tags=["Biblioteca A Arca do Saber"],
)

PAPEL_PUBLICADOR = {
    "ADMIN",
    "DIRECAO",
    "DIREÇÃO",
    "DIRETOR",
    "DIRETORA",
    "PROFESSOR",
}

BUCKET_PDFS = os.getenv("SUPABASE_LIBRARY_BUCKET", "biblioteca-pdfs")
DOMINIO_EMAIL_ESCOLAR = "@mindset.arcadosaber.mz"


def utilizador_autenticado(authorization: str | None):
    if not authorization:
        raise HTTPException(status_code=401, detail="Sessão necessária.")

    esquema, _, token = authorization.partition(" ")
    if esquema.lower() != "bearer" or not token:
        raise HTTPException(status_code=401, detail="Token inválido.")

    try:
        utilizador = obter_utilizador_por_token(token.strip())
    except ErroAutenticacao as erro:
        raise HTTPException(status_code=401, detail=str(erro)) from erro
    except Exception as erro:
        print(
            "Erro ao validar sessão da Biblioteca:",
            type(erro).__name__,
            str(erro)[:300],
        )
        raise HTTPException(
            status_code=503,
            detail="Não foi possível validar a sessão.",
        ) from erro

    if not utilizador["ativo"] or not utilizador["email_confirmado"]:
        raise HTTPException(
            status_code=403,
            detail="Conta inativa ou email não confirmado.",
        )

    email = str(utilizador.get("email", "")).strip().lower()
    if not email.endswith(DOMINIO_EMAIL_ESCOLAR):
        raise HTTPException(
            status_code=403,
            detail="A Biblioteca requer um email escolar confirmado.",
        )

    return utilizador


def consultar_tabela(nome_tabela: str, limite: int = 50):
    """
    Consulta os registos ativos de uma tabela da Biblioteca.
    Acesso ao Supabase feito exclusivamente pelo backend.
    """
    try:
        cliente = obter_cliente_supabase()

        consulta = (
            cliente.table(nome_tabela)
            .select("*")
            .limit(limite)
        )

        if nome_tabela in (
            "biblioteca_materiais",
            "biblioteca_livros",
            "biblioteca_videos",
        ):
            consulta = consulta.eq("ativo", True)

        resposta = consulta.execute()

        return resposta.data or []

    except Exception as erro:
        print(f"Erro ao consultar {nome_tabela}: {erro}")

        raise HTTPException(
            status_code=503,
            detail="Não foi possível consultar a Biblioteca.",
        )


@router.get("/estado")
def estado_biblioteca():
    """Verifica se as quatro tabelas estão acessíveis."""

    tabelas = [
        "biblioteca_materiais",
        "biblioteca_livros",
        "biblioteca_videos",
        "biblioteca_jornal",
    ]

    try:
        cliente = obter_cliente_supabase()
        resultado = {}

        for tabela in tabelas:
            resposta = (
                cliente.table(tabela)
                .select("*", count="exact")
                .limit(0)
                .execute()
            )

            resultado[tabela] = resposta.count or 0

        return {
            "status": "ok",
            "biblioteca": "conectada",
            "tabelas": resultado,
        }

    except Exception as erro:
        print(f"Erro ao verificar Biblioteca: {erro}")

        raise HTTPException(
            status_code=503,
            detail="Não foi possível verificar as tabelas da Biblioteca.",
        )


@router.get("/materiais")
def listar_materiais(
    limite: int = Query(default=50, ge=1, le=100),
    authorization: str | None = Header(default=None),
):
    """Lista materiais escolares ativos."""
    utilizador_autenticado(authorization)

    try:
        resposta = (
            obter_cliente_supabase()
            .table("biblioteca_materiais")
            .select(
                "id,titulo,descricao,disciplina,classe,tipo,tipo_material,criado_em"
            )
            .eq("ativo", True)
            .order("criado_em", desc=True)
            .limit(limite)
            .execute()
        )
        return {"materiais": resposta.data or []}
    except Exception as erro:
        print(f"Erro ao consultar materiais: {erro}")
        raise HTTPException(
            status_code=503,
            detail="Não foi possível consultar os materiais.",
        ) from erro


@router.get("/livros")
def listar_livros(
    limite: int = Query(default=50, ge=1, le=100),
    authorization: str | None = Header(default=None),
):
    """Lista livros ativos."""
    utilizador_autenticado(authorization)

    return {
        "livros": consultar_tabela(
            "biblioteca_livros", limite
        )
    }


@router.get("/videos")
def listar_videos(
    limite: int = Query(default=50, ge=1, le=100),
    authorization: str | None = Header(default=None),
):
    """Lista vídeos ativos."""
    utilizador_autenticado(authorization)

    return {
        "videos": consultar_tabela(
            "biblioteca_videos", limite
        )
    }


@router.get("/jornal")
def listar_jornal(
    limite: int = Query(default=50, ge=1, le=100),
    authorization: str | None = Header(default=None),
):
    """Lista apenas publicações do Jornal já publicadas."""
    utilizador_autenticado(authorization)

    registos = consultar_tabela(
        "biblioteca_jornal", limite
    )

    estados_publicados = {
        "publicado",
        "publicada",
        "published",
    }

    publicacoes = [
        registo
        for registo in registos
        if str(registo.get("estado", "")).strip().lower()
        in estados_publicados
    ]

    return {
        "publicacoes": publicacoes
    }


@router.post("/materiais")
async def publicar_material(
    arquivo: UploadFile = File(...),
    titulo: str = Form(...),
    descricao: str = Form(""),
    disciplina: str = Form(""),
    classe: str = Form(""),
    tipo_material: str = Form("PDF"),
    authorization: str | None = Header(default=None),
):
    utilizador = utilizador_autenticado(authorization)
    papel = str(utilizador["tipo"]).strip().upper()

    if papel not in PAPEL_PUBLICADOR:
        raise HTTPException(
            status_code=403,
            detail="Só professores e administradores podem publicar materiais.",
        )

    titulo = titulo.strip()
    if len(titulo) < 2:
        raise HTTPException(status_code=400, detail="Título inválido.")

    nome = str(arquivo.filename or "").lower()
    if not nome.endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Só são aceites ficheiros PDF.")

    conteudo = await arquivo.read()
    if not conteudo:
        raise HTTPException(status_code=400, detail="O PDF está vazio.")
    if len(conteudo) > 25 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="O PDF excede 25 MB.")

    try:
        PdfReader(BytesIO(conteudo))
    except Exception:
        raise HTTPException(status_code=400, detail="Não foi possível ler o PDF.")

    try:
        cliente = obter_cliente_supabase()
        caminho = (
            f"{datetime.now(timezone.utc).strftime('%Y/%m')}/"
            f"{uuid.uuid4().hex}.pdf"
        )

        cliente.storage.from_(BUCKET_PDFS).upload(
            caminho,
            conteudo,
            {
                "content-type": "application/pdf",
                "upsert": "false",
            },
        )

        material = (
            cliente.table("biblioteca_materiais")
            .insert({
                "titulo": titulo,
                "descricao": descricao.strip(),
                "disciplina": disciplina.strip(),
                "classe": classe.strip(),
                "tipo": tipo_material.strip() or "PDF",
                "tipo_material": tipo_material.strip() or "PDF",
                "ativo": True,
                "pdf_storage_path": caminho,
                "bucket": BUCKET_PDFS,
                "autor": utilizador["nome"],
                "autor_email": utilizador["email"],
            })
            .execute()
        )

        registos = material.data or []
        if not registos:
            raise RuntimeError("O Supabase não devolveu o material publicado.")

        material_id = registos[0].get("id")
        if material_id is None:
            raise RuntimeError("O material publicado não tem identificador.")
    except Exception as erro:
        if "caminho" in locals():
            try:
                cliente.storage.from_(BUCKET_PDFS).remove([caminho])
            except Exception as erro_remover:
                print(
                    "Erro ao remover PDF sem registo:",
                    type(erro_remover).__name__,
                    str(erro_remover)[:300],
                )
        print(f"Erro ao publicar material: {erro}")
        raise HTTPException(
            status_code=503,
            detail="Não foi possível publicar o material.",
        ) from erro

    notificacoes_enviadas = True
    if material_id:
        try:
            alunos = listar_alunos_confirmados()
            if alunos:
                cliente.table("biblioteca_notificacoes").insert([
                    {
                        "aluno_email": email,
                        "material_id": material_id,
                        "titulo": titulo,
                        "disciplina": disciplina.strip(),
                        "classe": classe.strip(),
                        "lida": False,
                    }
                    for email in alunos
                ]).execute()
        except Exception as erro:
            notificacoes_enviadas = False
            print(
                f"Erro ao criar notificações do material {material_id}: "
                f"{type(erro).__name__}: {str(erro)[:300]}"
            )

    texto_indexado = True
    if material_id:
        try:
            paginas = []
            leitor = PdfReader(BytesIO(conteudo))
            for indice, pagina in enumerate(leitor.pages, start=1):
                texto = pagina.extract_text() or ""
                if texto.strip():
                    paginas.append({
                        "numero": indice,
                        "texto": texto.strip(),
                    })

            cliente.table("biblioteca_documentos").insert({
                "material_id": material_id,
                "titulo": titulo,
                "texto_extraido": "\n\n".join(
                    f"[Página {pagina['numero']}]\n{pagina['texto']}"
                    for pagina in paginas
                ),
                "paginas": paginas,
                "idioma": "pt",
            }).execute()
            texto_indexado = bool(paginas)
        except Exception as erro:
            texto_indexado = False
            print(
                f"Erro ao indexar texto do PDF {material_id}: "
                f"{type(erro).__name__}: {str(erro)[:300]}"
            )

    return {
        "status": (
            "ok" if notificacoes_enviadas and texto_indexado else "partial"
        ),
        "message": "Material publicado com sucesso.",
        "notificacoes_enviadas": notificacoes_enviadas,
        "texto_indexado": texto_indexado,
        "material": registos[0],
    }


@router.get("/notificacoes")
def listar_notificacoes(
    authorization: str | None = Header(default=None),
):
    utilizador = utilizador_autenticado(authorization)

    try:
        cliente = obter_cliente_supabase()
        resposta = (
            cliente.table("biblioteca_notificacoes")
            .select("*")
            .eq("aluno_email", utilizador["email"].strip().lower())
            .eq("lida", False)
            .order("criada_em", desc=True)
            .limit(100)
            .execute()
        )
        return {"notificacoes": resposta.data or []}
    except Exception as erro:
        print(f"Erro ao consultar notificações: {erro}")
        raise HTTPException(
            status_code=503,
            detail="Não foi possível consultar as notificações.",
        )


@router.post("/notificacoes/{notificacao_id}/lida")
def marcar_notificacao_lida(
    notificacao_id: str,
    authorization: str | None = Header(default=None),
):
    utilizador = utilizador_autenticado(authorization)

    try:
        cliente = obter_cliente_supabase()
        resultado = (
            cliente.table("biblioteca_notificacoes")
            .update({"lida": True})
            .eq("id", notificacao_id)
            .eq("aluno_email", utilizador["email"].strip().lower())
            .execute()
        )
        if not resultado.data:
            raise HTTPException(
                status_code=404,
                detail="Notificação não encontrada.",
            )
        return {"status": "ok"}
    except HTTPException:
        raise
    except Exception as erro:
        print(f"Erro ao marcar notificação como lida: {erro}")
        raise HTTPException(
            status_code=503,
            detail="Não foi possível actualizar a notificação.",
        )


@router.get("/materiais/{material_id}/pdf")
def obter_pdf_material(
    material_id: str,
    authorization: str | None = Header(default=None),
):
    utilizador = utilizador_autenticado(authorization)

    try:
        cliente = obter_cliente_supabase()
        resultado = (
            cliente.table("biblioteca_materiais")
            .select("titulo,pdf_storage_path,bucket,ativo")
            .eq("id", material_id)
            .eq("ativo", True)
            .limit(1)
            .execute()
        )
        registos = resultado.data or []
        if not registos:
            raise HTTPException(status_code=404, detail="Material não encontrado.")

        material = registos[0]
        caminho = material.get("pdf_storage_path")
        bucket = material.get("bucket") or BUCKET_PDFS
        if not caminho:
            raise HTTPException(status_code=404, detail="PDF não disponível.")

        signed = cliente.storage.from_(bucket).create_signed_url(
            caminho,
            900,
        )
        url = signed.get("signedURL") or signed.get("signedUrl")
        if not url:
            raise HTTPException(
                status_code=503,
                detail="Não foi possível criar o acesso ao PDF.",
            )

        return {
            "status": "ok",
            "titulo": material["titulo"],
            "pdf_url": url,
            "expira_em_segundos": 900,
        }
    except HTTPException:
        raise
    except Exception as erro:
        print(f"Erro ao obter PDF do material: {erro}")
        raise HTTPException(
            status_code=503,
            detail="Não foi possível obter o PDF.",
        )


@router.get("/materiais/{material_id}/contexto")
def obter_contexto_material(
    material_id: str,
    authorization: str | None = Header(default=None),
):
    utilizador_autenticado(authorization)

    try:
        cliente = obter_cliente_supabase()
        resposta = (
            cliente.table("biblioteca_documentos")
            .select("titulo,texto_extraido,paginas")
            .eq("material_id", material_id)
            .limit(1)
            .execute()
        )
        registos = resposta.data or []
        if not registos:
            raise HTTPException(status_code=404, detail="Texto não indexado.")

        documento = registos[0]
        texto = documento.get("texto_extraido") or ""
        if not texto.strip():
            raise HTTPException(
                status_code=404,
                detail="O PDF não contém texto extraível para a IA.",
            )
        return {
            "status": "ok",
            "titulo": documento["titulo"],
            "texto": texto,
            "paginas": documento.get("paginas") or [],
        }
    except HTTPException:
        raise
    except Exception as erro:
        print(f"Erro ao obter contexto do material: {erro}")
        raise HTTPException(
            status_code=503,
            detail="Não foi possível obter o contexto do material.",
        )
