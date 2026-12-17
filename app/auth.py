
import hashlib
import hmac
import os
import secrets

from pathlib import Path

from argon2 import PasswordHasher, Type
from argon2.exceptions import (
    InvalidHashError,
    VerificationError,
    VerifyMismatchError
)

from dotenv import load_dotenv


# =========================================================
# CONFIGURAÇÃO
# =========================================================

PROJECT_DIR = Path(__file__).resolve().parent.parent

load_dotenv(PROJECT_DIR / ".env")

SECRET_KEY = os.getenv("MEU_EXTRATO_SECRET_KEY")

if not SECRET_KEY or len(SECRET_KEY.encode("utf-8")) < 32:
    raise RuntimeError(
        "MEU_EXTRATO_SECRET_KEY não configurada "
        "ou possui tamanho insuficiente."
    )


# =========================================================
# HASH DE SENHAS
# =========================================================

password_hasher = PasswordHasher(
    type=Type.ID
)


def gerar_hash_senha(senha: str) -> str:
    """
    Gera um hash Argon2id para armazenar a senha.
    A senha original nunca é armazenada.
    """

    return password_hasher.hash(senha)


def verificar_senha(
    senha: str,
    senha_hash: str
) -> bool:
    """
    Verifica se a senha corresponde ao hash armazenado.
    """

    try:
        return password_hasher.verify(
            senha_hash,
            senha
        )

    except (
        VerifyMismatchError,
        VerificationError,
        InvalidHashError
    ):
        return False


# =========================================================
# GERAÇÃO DE SESSÕES
# =========================================================

def gerar_token_sessao() -> str:
    """
    Gera um identificador aleatório para a sessão.
    """

    return secrets.token_urlsafe(32)


def gerar_token_csrf() -> str:
    """
    Gera um token para proteção contra CSRF.
    """

    return secrets.token_urlsafe(32)


# =========================================================
# PROTEÇÃO DOS TOKENS
# =========================================================

def gerar_hash_token(token: str) -> str:
    """
    Gera um HMAC SHA-256 do token.
    O token original não precisa ser armazenado no banco.
    """

    return hmac.new(
        SECRET_KEY.encode("utf-8"),
        token.encode("utf-8"),
        hashlib.sha256
    ).hexdigest()


def verificar_hash_token(
    token: str,
    token_hash: str
) -> bool:
    """
    Compara o token recebido com o hash armazenado.
    """

    hash_calculado = gerar_hash_token(token)

    return hmac.compare_digest(
        hash_calculado,
        token_hash
    )
