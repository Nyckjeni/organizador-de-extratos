
import os

from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request

from app.auth import (
    gerar_token_sessao,
    gerar_token_csrf,
    gerar_hash_token,
    verificar_hash_token
)

from app.database import conectar_banco


# =========================================================
# CONFIGURAÇÕES
# =========================================================

COOKIE_SESSAO = "meu_extrato_session"
COOKIE_CSRF = "meu_extrato_csrf"

DURACAO_SESSAO_HORAS = 12

ORIGENS_PERMITIDAS = {
    "http://127.0.0.1:5500",
    "http://localhost:5500",
    "http://127.0.0.1:8000",
    "http://localhost:8000",
}

ORIGEM_PRODUCAO = os.getenv(
    "MEU_EXTRATO_ORIGIN",
    ""
).strip().rstrip("/")

if ORIGEM_PRODUCAO:
    ORIGENS_PERMITIDAS.add(ORIGEM_PRODUCAO)

# =========================================================
# DATA E HORA
# =========================================================


def obter_data_atual():

    return datetime.now(
        timezone.utc
    )


# =========================================================
# VALIDAR ORIGEM DAS REQUISIÇÕES
# =========================================================

def validar_origem(request: Request):
    """
    Aceita operações de alteração somente quando
    a requisição vem do frontend local autorizado.
    """

    origem = request.headers.get("Origin")

    if origem not in ORIGENS_PERMITIDAS:

        raise HTTPException(
            status_code=403,
            detail="Origem da requisição não autorizada."
        )

    return True

# =========================================================
# CRIAR SESSÃO
# =========================================================


def criar_sessao(usuario_id: str) -> dict:
    """
    Cria uma sessão para o usuário autenticado.

    O banco armazena apenas os hashes dos tokens.
    Os tokens originais são entregues ao navegador.
    """

    token_sessao = gerar_token_sessao()
    token_csrf = gerar_token_csrf()

    agora = obter_data_atual()

    expiracao = agora + timedelta(
        hours=DURACAO_SESSAO_HORAS
    )

    with conectar_banco() as conexao:

        conexao.execute("""
            INSERT INTO sessoes (
                token_hash,
                csrf_token_hash,
                usuario_id,
                criada_em,
                expira_em,
                revogada_em
            )
            VALUES (?, ?, ?, ?, ?, NULL)
        """, (
            gerar_hash_token(token_sessao),
            gerar_hash_token(token_csrf),
            usuario_id,
            agora.isoformat(timespec="seconds"),
            expiracao.isoformat(timespec="seconds")
        ))

    return {
        "token_sessao": token_sessao,
        "token_csrf": token_csrf,
        "expira_em": expiracao
    }


# =========================================================
# IDENTIFICAR USUÁRIO AUTENTICADO
# =========================================================

def obter_usuario_atual(request: Request) -> dict:
    """
    Valida o cookie de sessão e identifica o usuário.

    Retorna erro 401 quando não existe uma sessão válida.
    """

    token_sessao = request.cookies.get(
        COOKIE_SESSAO
    )

    if not token_sessao:

        raise HTTPException(
            status_code=401,
            detail="Autenticação necessária."
        )

    token_hash = gerar_hash_token(
        token_sessao
    )

    agora = obter_data_atual().isoformat(
        timespec="seconds"
    )

    with conectar_banco() as conexao:

        resultado = conexao.execute("""
            SELECT
                usuarios.id,
                usuarios.nome,
                usuarios.email,
                usuarios.perfil,
                sessoes.token_hash,
                sessoes.csrf_token_hash,
                sessoes.expira_em
            FROM sessoes
            INNER JOIN usuarios
                ON usuarios.id = sessoes.usuario_id
            WHERE sessoes.token_hash = ?
              AND sessoes.revogada_em IS NULL
              AND sessoes.expira_em > ?
              AND usuarios.ativo = 1
        """, (
            token_hash,
            agora
        )).fetchone()

    if resultado is None:

        raise HTTPException(
            status_code=401,
            detail="Sessão inválida ou expirada."
        )

    return dict(resultado)


# =========================================================
# VALIDAR PROTEÇÃO CSRF
# =========================================================

def verificar_csrf(
    request: Request,
    usuario: dict
):
    """
    Valida o token CSRF recebido no cabeçalho HTTP.

    Também verifica se o cookie CSRF corresponde
    ao token registrado na sessão.
    """

    token_cookie = request.cookies.get(
        COOKIE_CSRF
    )

    token_header = request.headers.get(
        "X-CSRF-Token"
    )

    if not token_cookie or not token_header:

        raise HTTPException(
            status_code=403,
            detail="Token de segurança ausente."
        )

    if token_cookie != token_header:

        raise HTTPException(
            status_code=403,
            detail="Token de segurança inválido."
        )

    if not verificar_hash_token(
        token_header,
        usuario["csrf_token_hash"]
    ):

        raise HTTPException(
            status_code=403,
            detail="Token de segurança inválido."
        )

    return True


# =========================================================
# REVOGAR SESSÃO
# =========================================================

def revogar_sessao(token_sessao: str):
    """
    Invalida uma sessão no banco de dados.
    """

    if not token_sessao:
        return

    agora = obter_data_atual().isoformat(
        timespec="seconds"
    )

    token_hash = gerar_hash_token(
        token_sessao
    )

    with conectar_banco() as conexao:

        conexao.execute("""
            UPDATE sessoes
            SET revogada_em = ?
            WHERE token_hash = ?
              AND revogada_em IS NULL
        """, (
            agora,
            token_hash
        ))


# =========================================================
# EXIGIR AUTENTICAÇÃO E PROTEÇÃO CSRF
# =========================================================

def exigir_autenticacao_csrf(
    request: Request,
    usuario: dict = Depends(obter_usuario_atual)
):
    """
    Exige uma sessão válida e um token CSRF correto.
    """

    validar_origem(request)

    verificar_csrf(
        request,
        usuario
    )

    return usuario
