
import os
import sqlite3
import uuid

from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

from app.auth import gerar_hash_senha


# =========================================================
# CAMINHOS E CONFIGURAÇÕES
# =========================================================

BASE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BASE_DIR.parent

DADOS_DIR = PROJECT_DIR / "dados"
BANCO_DADOS = DADOS_DIR / "extratos.db"

DADOS_DIR.mkdir(parents=True, exist_ok=True)

load_dotenv(PROJECT_DIR / ".env")


# =========================================================
# CONEXÃO COM O SQLITE
# =========================================================

@contextmanager
def conectar_banco(caminho: Path = BANCO_DADOS):

    conexao = sqlite3.connect(caminho)
    conexao.row_factory = sqlite3.Row

    conexao.execute("PRAGMA foreign_keys = ON")
    conexao.execute("PRAGMA busy_timeout = 5000")

    try:
        yield conexao
        conexao.commit()

    except Exception:
        conexao.rollback()
        raise

    finally:
        conexao.close()


# =========================================================
# INICIALIZAÇÃO E MIGRAÇÃO DO BANCO
# =========================================================

def inicializar_banco(caminho: Path = BANCO_DADOS):

    email_admin = os.getenv(
        "MEU_EXTRATO_ADMIN_EMAIL",
        ""
    ).strip().lower()

    senha_admin = os.getenv(
        "MEU_EXTRATO_ADMIN_PASSWORD",
        ""
    )

    with conectar_banco(caminho) as conexao:

        # -------------------------------------------------
        # TABELA DE USUÁRIOS
        # -------------------------------------------------

        conexao.execute("""
            CREATE TABLE IF NOT EXISTS usuarios (
                id TEXT PRIMARY KEY,
                nome TEXT NOT NULL,
                email TEXT NOT NULL COLLATE NOCASE UNIQUE,
                senha_hash TEXT NOT NULL,
                perfil TEXT NOT NULL
                    CHECK (perfil IN ('admin', 'usuario')),
                ativo INTEGER NOT NULL DEFAULT 1
                    CHECK (ativo IN (0, 1)),
                criado_em TEXT NOT NULL
            )
        """)

        # -------------------------------------------------
        # TABELA DE SESSÕES
        # -------------------------------------------------

        conexao.execute("""
            CREATE TABLE IF NOT EXISTS sessoes (
                token_hash TEXT PRIMARY KEY,
                csrf_token_hash TEXT NOT NULL,
                usuario_id TEXT NOT NULL,
                criada_em TEXT NOT NULL,
                expira_em TEXT NOT NULL,
                revogada_em TEXT,

                FOREIGN KEY (usuario_id)
                    REFERENCES usuarios(id)
                    ON DELETE CASCADE
            )
        """)

        # -------------------------------------------------
        # TABELA DE RECUPERAÇÃO DE SENHA
        # -------------------------------------------------

        conexao.execute("""
            CREATE TABLE IF NOT EXISTS recuperacoes_senha (
                token_hash TEXT PRIMARY KEY,
                usuario_id TEXT NOT NULL,
                criada_em TEXT NOT NULL,
                expira_em TEXT NOT NULL,
                usada_em TEXT,

                FOREIGN KEY (usuario_id)
                    REFERENCES usuarios(id)
                    ON DELETE CASCADE
            )
        """)

        # -------------------------------------------------
        # TABELA DE CONTROLE DE SOLICITAÇÕES
        # -------------------------------------------------

        conexao.execute("""
            CREATE TABLE IF NOT EXISTS solicitacoes_recuperacao (
                id TEXT PRIMARY KEY,
                email_hash TEXT NOT NULL,
                ip_hash TEXT NOT NULL,
                solicitada_em TEXT NOT NULL
            )
        """)

        # -------------------------------------------------
        # TABELA DE EXTRATOS
        # Compatibilidade com o banco anterior.
        # -------------------------------------------------

        conexao.execute("""
            CREATE TABLE IF NOT EXISTS extratos (
                job_id TEXT PRIMARY KEY,
                nome_original TEXT NOT NULL,
                nome_saida TEXT NOT NULL,
                data_importacao TEXT NOT NULL,
                movimentacoes INTEGER NOT NULL,
                recebimentos INTEGER NOT NULL,
                total_recebido REAL NOT NULL,
                total_pago REAL NOT NULL,
                saldo REAL NOT NULL,
                linhas_ignoradas TEXT,
                registros TEXT NOT NULL
            )
        """)

        # -------------------------------------------------
        # VERIFICAR E ADICIONAR USUARIO_ID
        # -------------------------------------------------

        colunas = {
            coluna["name"]
            for coluna in conexao.execute(
                "PRAGMA table_info(extratos)"
            ).fetchall()
        }

        if "usuario_id" not in colunas:

            conexao.execute("""
                ALTER TABLE extratos
                ADD COLUMN usuario_id TEXT
                REFERENCES usuarios(id)
            """)

        # -------------------------------------------------
        # LOCALIZAR OU CRIAR ADMINISTRADOR
        # -------------------------------------------------

        administrador = conexao.execute("""
            SELECT id
            FROM usuarios
            WHERE perfil = 'admin'
            ORDER BY criado_em
            LIMIT 1
        """).fetchone()

        if administrador is None:

            if not email_admin or not senha_admin:

                raise RuntimeError(
                    "Configure MEU_EXTRATO_ADMIN_EMAIL e "
                    "MEU_EXTRATO_ADMIN_PASSWORD no arquivo .env."
                )

            if len(senha_admin) < 12:

                raise RuntimeError(
                    "A senha administrativa precisa ter "
                    "pelo menos 12 caracteres."
                )

            usuario_id = str(uuid.uuid4())

            senha_hash = gerar_hash_senha(
                senha_admin
            )

            agora = datetime.now(
                timezone.utc
            ).isoformat(timespec="seconds")

            conexao.execute("""
                INSERT INTO usuarios (
                    id,
                    nome,
                    email,
                    senha_hash,
                    perfil,
                    ativo,
                    criado_em
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                usuario_id,
                "Administrador",
                email_admin,
                senha_hash,
                "admin",
                1,
                agora
            ))

            administrador_id = usuario_id

        else:

            administrador_id = administrador["id"]

        # -------------------------------------------------
        # ASSOCIAR EXTRATOS ANTIGOS AO ADMINISTRADOR
        # -------------------------------------------------

        conexao.execute("""
            UPDATE extratos
            SET usuario_id = ?
            WHERE usuario_id IS NULL
        """, (administrador_id,))

        # -------------------------------------------------
        # ÍNDICES PARA CONSULTAS
        # -------------------------------------------------

        conexao.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_extratos_usuario_data
            ON extratos(usuario_id, data_importacao)
        """)

        conexao.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_sessoes_usuario
            ON sessoes(usuario_id)
        """)

        conexao.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_recuperacoes_usuario
            ON recuperacoes_senha(usuario_id)
        """)

        conexao.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_solicitacoes_email_data
            ON solicitacoes_recuperacao(email_hash, solicitada_em)
        """)

        conexao.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_solicitacoes_ip_data
            ON solicitacoes_recuperacao(ip_hash, solicitada_em)
        """)
