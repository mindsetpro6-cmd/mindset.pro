import sqlite3
from pathlib import Path
import hashlib

BASE_DIR = Path(__file__).resolve().parent
DATABASE_FILE = BASE_DIR / "mindset.db"


def conectar():
    return sqlite3.connect(DATABASE_FILE)


def criar_tabelas():
    conn = conectar()
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS utilizadores (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            nome TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            tipo TEXT NOT NULL DEFAULT 'ALUNO',
            classe TEXT,
            disciplina TEXT,
            ativo INTEGER NOT NULL DEFAULT 1,
            email_confirmado INTEGER NOT NULL DEFAULT 0,
            criado_em TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS sessoes (
            token TEXT PRIMARY KEY,
            utilizador_id INTEGER NOT NULL,
            criado_em TEXT DEFAULT CURRENT_TIMESTAMP,
            expira_em TEXT NOT NULL,
            FOREIGN KEY (utilizador_id) REFERENCES utilizadores(id)
        )
    """)

    conn.commit()
    conn.close()


def hash_password(password):
    return hashlib.sha256(
        password.encode("utf-8")
    ).hexdigest()


def criar_utilizador(
    nome,
    email,
    password,
    tipo="ALUNO",
    classe=None,
    disciplina=None,
    email_confirmado=False
):
    criar_tabelas()

    conn = conectar()
    cursor = conn.cursor()

    try:
        cursor.execute("""
            INSERT INTO utilizadores (
                nome,
                email,
                password_hash,
                tipo,
                classe,
                disciplina,
                email_confirmado
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            nome.strip(),
            email.strip().lower(),
            hash_password(password),
            tipo,
            classe,
            disciplina,
            1 if email_confirmado else 0
        ))

        conn.commit()
        return cursor.lastrowid

    except sqlite3.IntegrityError:
        return None

    finally:
        conn.close()


def obter_utilizador_por_email(email):
    criar_tabelas()

    conn = conectar()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT
            id,
            nome,
            email,
            tipo,
            classe,
            disciplina,
            ativo,
            email_confirmado,
            criado_em
        FROM utilizadores
        WHERE email = ?
    """, (
        email.strip().lower(),
    ))

    utilizador = cursor.fetchone()
    conn.close()

    if not utilizador:
        return None

    return {
        "id": utilizador[0],
        "nome": utilizador[1],
        "email": utilizador[2],
        "tipo": utilizador[3],
        "classe": utilizador[4],
        "disciplina": utilizador[5],
        "ativo": utilizador[6],
        "email_confirmado": utilizador[7],
        "criado_em": utilizador[8]
    }


def autenticar_utilizador(email, password):
    criar_tabelas()

    conn = conectar()
    cursor = conn.cursor()

    cursor.execute("""
        SELECT
            id,
            nome,
            email,
            tipo,
            classe,
            disciplina,
            ativo,
            email_confirmado,
            criado_em
        FROM utilizadores
        WHERE email = ?
        AND password_hash = ?
        AND ativo = 1
    """, (
        email.strip().lower(),
        hash_password(password)
    ))

    utilizador = cursor.fetchone()
    conn.close()

    if not utilizador:
        return None

    return {
        "id": utilizador[0],
        "nome": utilizador[1],
        "email": utilizador[2],
        "tipo": utilizador[3],
        "classe": utilizador[4],
        "disciplina": utilizador[5],
        "ativo": utilizador[6],
        "email_confirmado": utilizador[7],
        "criado_em": utilizador[8]
    }


def confirmar_email(email):
    criar_tabelas()

    conn = conectar()
    cursor = conn.cursor()

    cursor.execute("""
        UPDATE utilizadores
        SET email_confirmado = 1
        WHERE email = ?
    """, (
        email.strip().lower(),
    ))

    conn.commit()
    alterados = cursor.rowcount
    conn.close()

    return alterados > 0


def criar_sessao(utilizador_id, token, expira_em):
    criar_tabelas()

    conn = conectar()
    cursor = conn.cursor()
    cursor.execute(
        "DELETE FROM sessoes WHERE utilizador_id = ?",
        (utilizador_id,)
    )
    cursor.execute(
        """
        INSERT INTO sessoes (token, utilizador_id, expira_em)
        VALUES (?, ?, ?)
        """,
        (
            token,
            utilizador_id,
            expira_em,
        )
    )
    conn.commit()
    conn.close()


def obter_sessao(token):
    criar_tabelas()

    conn = conectar()
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT
            u.id,
            u.nome,
            u.email,
            u.tipo,
            u.classe,
            u.disciplina,
            u.ativo,
            u.email_confirmado,
            s.expira_em
        FROM sessoes s
        JOIN utilizadores u ON u.id = s.utilizador_id
        WHERE s.token = ?
        """,
        (token,)
    )
    sessao = cursor.fetchone()
    conn.close()

    if not sessao:
        return None

    return {
        "id": sessao[0],
        "nome": sessao[1],
        "email": sessao[2],
        "tipo": sessao[3],
        "classe": sessao[4],
        "disciplina": sessao[5],
        "ativo": sessao[6],
        "email_confirmado": sessao[7],
        "expira_em": sessao[8],
    }


def listar_alunos_confirmados():
    criar_tabelas()

    conn = conectar()
    cursor = conn.cursor()
    cursor.execute(
        """
        SELECT DISTINCT lower(trim(email))
        FROM utilizadores
        WHERE ativo = 1
        AND email_confirmado = 1
        AND tipo LIKE 'ALUNO%'
        AND lower(trim(email)) LIKE '%@mindset.arcadosaber.mz'
        """
    )
    emails = [linha[0] for linha in cursor.fetchall()]
    conn.close()
    return emails


def terminar_sessao(token):
    criar_tabelas()

    conn = conectar()
    cursor = conn.cursor()
    cursor.execute(
        "DELETE FROM sessoes WHERE token = ?",
        (token,)
    )
    conn.commit()
    alterados = cursor.rowcount
    conn.close()
    return alterados > 0


if __name__ == "__main__":
    criar_tabelas()
    print("BASE DE DADOS MINDSET PRO CRIADA COM SUCESSO")
    print(DATABASE_FILE)
