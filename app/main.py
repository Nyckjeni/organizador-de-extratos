
import json
import shutil
import sqlite3
import uuid
import os
import secrets
import smtplib
import logging

from datetime import datetime, timezone, timedelta
from pathlib import Path
from email.message import EmailMessage
from urllib.parse import urlencode
from fastapi import (
    Depends,
    FastAPI,
    File,
    Form,
    HTTPException,
    Request,
    Response,
    UploadFile
)

from fastapi.middleware.cors import CORSMiddleware
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from app.auth import (
    gerar_hash_senha,
    gerar_hash_token,
    verificar_senha,
    verificar_hash_token
)

from app.database import (
    conectar_banco,
    inicializar_banco
)

from app.security import (
    COOKIE_SESSAO,
    COOKIE_CSRF,
    criar_sessao,
    obter_usuario_atual,
    validar_origem,
    exigir_autenticacao_csrf,
    revogar_sessao
)

from app.services.processador import (
    analisar_arquivo,
    processar_extrato
)


# =========================================================
# CAMINHOS E CONFIGURAÇÕES
# =========================================================

BASE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BASE_DIR.parent

DADOS_DIR = PROJECT_DIR / "dados"

# Armazenamento legado dos extratos anteriores.
ARMAZENAMENTO_DIR = DADOS_DIR / "extratos"

# Armazenamento individual dos usuários.
USUARIOS_DIR = DADOS_DIR / "usuarios"

FORMATOS_PERMITIDOS = {
    ".csv",
    ".xlsx",
    ".xls"
}

DADOS_DIR.mkdir(parents=True, exist_ok=True)
ARMAZENAMENTO_DIR.mkdir(parents=True, exist_ok=True)
USUARIOS_DIR.mkdir(parents=True, exist_ok=True)

DURACAO_SESSAO_SEGUNDOS = 12 * 60 * 60

COOKIE_SECURE = os.getenv(
    "MEU_EXTRATO_COOKIE_SECURE",
    "false"
).strip().lower() == "true"

# =========================================================
# CONFIGURAÇÕES DE RECUPERAÇÃO DE SENHA
# =========================================================

DURACAO_TOKEN_RECUPERACAO_MINUTOS = 20

JANELA_LIMITE_RECUPERACAO_MINUTOS = 15

LIMITE_RECUPERACAO_EMAIL = 3

LIMITE_RECUPERACAO_IP = 5

SMTP_HOST = "smtp.gmail.com"
SMTP_PORTA = 587

EMAIL_REMETENTE = os.getenv("MEU_EXTRATO_EMAIL", "").strip()

SENHA_APLICATIVO_EMAIL = os.getenv(
    "MEU_EXTRATO_EMAIL_SENHA",
    ""
).replace(" ", "")

URL_FRONTEND_RECUPERACAO = (
    os.getenv(
        "MEU_EXTRATO_ORIGIN",
        "http://127.0.0.1:5500"
    ).strip().rstrip("/") + "/"
)
# =========================================================
# MODELOS DE REQUISIÇÃO
# =========================================================

class LoginRequest(BaseModel):
    email: str
    senha: str


class CriarUsuarioRequest(BaseModel):
    nome: str
    email: str
    senha: str


class SolicitarRecuperacaoRequest(BaseModel):
    email: str


class RedefinirSenhaRequest(BaseModel):
    token: str
    nova_senha: str


# =========================================================
# CONFIGURAÇÃO DO FASTAPI
# =========================================================

app = FastAPI(
    title="Meu Extrato",
    description=(
        "Sistema privado para processamento e organização "
        "de extratos bancários."
    ),
    version="2.0.0"
)


# =========================================================
# CONFIGURAÇÃO CORS
# =========================================================

ORIGEM_PRODUCAO = os.getenv(
    "MEU_EXTRATO_ORIGIN",
    ""
).strip().rstrip("/")

ORIGENS_PERMITIDAS = [
    "http://127.0.0.1:5500",
    "http://localhost:5500",
    "http://127.0.0.1:8000",
    "http://localhost:8000"
]

if ORIGEM_PRODUCAO:
    ORIGENS_PERMITIDAS.append(ORIGEM_PRODUCAO)

app.add_middleware(
    CORSMiddleware,
    allow_origins=ORIGENS_PERMITIDAS,
    allow_credentials=True,
    allow_methods=[
        "GET",
        "POST",
        "DELETE"
    ],
    allow_headers=[
        "Content-Type",
        "X-CSRF-Token"
    ]
)


# =========================================================
# INICIALIZAÇÃO DO BANCO DE DADOS
# =========================================================

inicializar_banco()


# =========================================================
# FUNÇÕES AUXILIARES
# =========================================================

def validar_arquivo(nome_arquivo: str):

    extensao = Path(nome_arquivo).suffix.lower()

    if extensao not in FORMATOS_PERMITIDOS:

        raise HTTPException(
            status_code=400,
            detail=(
                "Formato inválido. "
                "Envie um arquivo CSV, XLSX ou XLS."
            )
        )


def buscar_extrato(
    job_id: str,
    usuario_id: str
):
    """
    Busca um extrato pertencente ao usuário autenticado.

    Um usuário não consegue consultar registros
    pertencentes a outra conta.
    """

    try:
        uuid.UUID(job_id)

    except (ValueError, TypeError, AttributeError):
        return None

    with conectar_banco() as conexao:

        return conexao.execute(
            """
            SELECT *
            FROM extratos
            WHERE job_id = ?
              AND usuario_id = ?
            """,
            (
                job_id,
                usuario_id
            )
        ).fetchone()


def obter_pasta_extrato(
    job_id: str,
    usuario_id: str,
    permitir_legado: bool = False
) -> Path:
    """
    Retorna a pasta de um extrato.

    Novos arquivos ficam separados por usuário.

    O armazenamento antigo só pode ser acessado
    pelo administrador, para preservar os registros
    anteriores à implementação das contas.
    """

    try:
        uuid.UUID(job_id)
        uuid.UUID(usuario_id)

    except (ValueError, TypeError, AttributeError):

        raise HTTPException(
            status_code=404,
            detail="Extrato não encontrado."
        )

    pasta_usuario_base = (
        USUARIOS_DIR / usuario_id
    ).resolve()

    pasta_usuario = (
        pasta_usuario_base / job_id
    ).resolve()

    if pasta_usuario.parent != pasta_usuario_base:

        raise HTTPException(
            status_code=404,
            detail="Extrato não encontrado."
        )

    # Prioriza sempre o armazenamento individual.
    if pasta_usuario.is_dir():
        return pasta_usuario

    # Compatibilidade com os arquivos antigos.
    if permitir_legado:

        pasta_legada_base = ARMAZENAMENTO_DIR.resolve()

        pasta_legada = (
            pasta_legada_base / job_id
        ).resolve()

        if pasta_legada.parent != pasta_legada_base:

            raise HTTPException(
                status_code=404,
                detail="Extrato não encontrado."
            )

        if pasta_legada.is_dir():
            return pasta_legada

    return pasta_usuario


def registrar_extrato(
    resultado: dict,
    usuario_id: str
):
    """
    Registra o extrato e seu proprietário no banco.
    """

    with conectar_banco() as conexao:

        conexao.execute("""
            INSERT INTO extratos (
                job_id,
                nome_original,
                nome_saida,
                data_importacao,
                movimentacoes,
                recebimentos,
                total_recebido,
                total_pago,
                saldo,
                linhas_ignoradas,
                registros,
                usuario_id
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (

            resultado["job_id"],

            resultado["nome_original"],

            resultado["nome_saida"],

            datetime.now(
                timezone.utc
            ).isoformat(timespec="seconds"),

            resultado["movimentacoes"],

            resultado["recebimentos"],

            resultado["total_recebido"],

            resultado["total_pago"],

            resultado["saldo"],

            json.dumps(
                resultado["linhas_ignoradas"],
                ensure_ascii=False,
                default=str
            ),

            json.dumps(
                resultado["registros"],
                ensure_ascii=False,
                default=str
            ),

            usuario_id

        ))


def obter_dados_usuario(usuario: dict) -> dict:
    """
    Retorna somente os dados públicos da conta.
    """

    return {
        "id": usuario["id"],
        "nome": usuario["nome"],
        "email": usuario["email"],
        "perfil": usuario["perfil"]
    }


def configurar_cookies(
    response: Response,
    dados_sessao: dict
):
    """
    Configura os cookies de autenticação.

    O cookie da sessão não pode ser acessado
    diretamente pelo JavaScript.
    """

    response.set_cookie(
        key=COOKIE_SESSAO,
        value=dados_sessao["token_sessao"],
        max_age=DURACAO_SESSAO_SEGUNDOS,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="strict",
        path="/"
    )

    response.set_cookie(
        key=COOKIE_CSRF,
        value=dados_sessao["token_csrf"],
        max_age=DURACAO_SESSAO_SEGUNDOS,
        httponly=False,
        secure=COOKIE_SECURE,
        samesite="strict",
        path="/"
    )


def limpar_cookies(response: Response):
    """
    Remove os cookies da sessão e do CSRF.
    """

    response.delete_cookie(
        key=COOKIE_SESSAO,
        path="/",
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="strict"
    )

    response.delete_cookie(
        key=COOKIE_CSRF,
        path="/",
        httponly=False,
        secure=COOKIE_SECURE,
        samesite="strict"
    )


def validar_email(email: str) -> str:
    """
    Normaliza e verifica o formato básico do e-mail.
    """

    email = email.strip().lower()

    if (
        not email
        or "@" not in email
        or email.startswith("@")
        or email.endswith("@")
        or " " in email
    ):

        raise HTTPException(
            status_code=400,
            detail="Informe um endereço de e-mail válido."
        )

    return email


# =========================================================
# FUNÇÕES AUXILIARES DE RECUPERAÇÃO DE SENHA
# =========================================================

def registrar_solicitacao_recuperacao(
    email: str,
    ip: str
) -> bool:
    """
    Controla a quantidade de solicitações de recuperação.

    Limites:
    3 solicitações por e-mail em 15 minutos.
    5 solicitações por IP em 15 minutos.

    E-mail e IP são armazenados somente como HMAC.
    """

    agora = datetime.now(timezone.utc)

    agora_iso = agora.isoformat(timespec="seconds")

    limite_tempo = (
        agora - timedelta(
            minutes=JANELA_LIMITE_RECUPERACAO_MINUTOS
        )
    ).isoformat(timespec="seconds")

    limite_limpeza = (
        agora - timedelta(hours=24)
    ).isoformat(timespec="seconds")

    email_hash = gerar_hash_token(email)
    ip_hash = gerar_hash_token(ip)

    with conectar_banco() as conexao:

        conexao.execute(
            """
            DELETE FROM solicitacoes_recuperacao
            WHERE solicitada_em < ?
            """,
            (limite_limpeza,)
        )

        total_email = conexao.execute(
            """
            SELECT COUNT(*)
            FROM solicitacoes_recuperacao
            WHERE email_hash = ?
              AND solicitada_em >= ?
            """,
            (email_hash, limite_tempo)
        ).fetchone()[0]

        total_ip = conexao.execute(
            """
            SELECT COUNT(*)
            FROM solicitacoes_recuperacao
            WHERE ip_hash = ?
              AND solicitada_em >= ?
            """,
            (ip_hash, limite_tempo)
        ).fetchone()[0]

        if (
            total_email >= LIMITE_RECUPERACAO_EMAIL
            or total_ip >= LIMITE_RECUPERACAO_IP
        ):
            return False

        conexao.execute(
            """
            INSERT INTO solicitacoes_recuperacao (
                id,
                email_hash,
                ip_hash,
                solicitada_em
            )
            VALUES (?, ?, ?, ?)
            """,
            (
                str(uuid.uuid4()),
                email_hash,
                ip_hash,
                agora_iso
            )
        )

    return True


def criar_token_recuperacao(
    usuario_id: str
) -> str:
    """
    Gera um token aleatório e armazena somente seu HMAC.

    Tokens anteriores do mesmo usuário são invalidados.
    """

    token = secrets.token_urlsafe(32)

    token_hash = gerar_hash_token(token)

    agora = datetime.now(timezone.utc)

    criada_em = agora.isoformat(timespec="seconds")

    expira_em = (
        agora + timedelta(
            minutes=DURACAO_TOKEN_RECUPERACAO_MINUTOS
        )
    ).isoformat(timespec="seconds")

    with conectar_banco() as conexao:

        conexao.execute(
            """
            DELETE FROM recuperacoes_senha
            WHERE usuario_id = ?
            """,
            (usuario_id,)
        )

        conexao.execute(
            """
            INSERT INTO recuperacoes_senha (
                token_hash,
                usuario_id,
                criada_em,
                expira_em,
                usada_em
            )
            VALUES (?, ?, ?, ?, NULL)
            """,
            (
                token_hash,
                usuario_id,
                criada_em,
                expira_em
            )
        )

    return token


def enviar_email_recuperacao(
    email_destinatario: str,
    token: str
):
    """
    Envia o link de recuperação pelo Gmail SMTP.

    O token não é registrado em logs.
    """

    if not EMAIL_REMETENTE or not SENHA_APLICATIVO_EMAIL:
        raise RuntimeError(
            "As configurações de e-mail não foram definidas."
        )

    parametros = urlencode({
        "token": token
    })

    link_recuperacao = (
        f"{URL_FRONTEND_RECUPERACAO}?{parametros}"
    )

    mensagem = EmailMessage()

    mensagem["Subject"] = "Recuperação de senha | Meu Extrato"
    mensagem["From"] = EMAIL_REMETENTE
    mensagem["To"] = email_destinatario

    mensagem.set_content(
        f"""
Olá!

Recebemos uma solicitação para redefinir a senha
da sua conta no Meu Extrato.

Para criar uma nova senha, acesse o link:

{link_recuperacao}

Este link é válido por
{DURACAO_TOKEN_RECUPERACAO_MINUTOS} minutos
e poderá ser utilizado apenas uma vez.

Se você não solicitou essa alteração, ignore este e-mail.

Atenciosamente,
Equipe Meu Extrato
"""
    )

    with smtplib.SMTP(
    SMTP_HOST,
    SMTP_PORTA,
    timeout=20
    ) as servidor:

        servidor.ehlo()

        servidor.starttls()

        servidor.ehlo()

        servidor.login(
            EMAIL_REMETENTE,
            SENHA_APLICATIVO_EMAIL
        )

        servidor.send_message(mensagem)


# =========================================================
# ENDPOINTS DE RECUPERAÇÃO DE SENHA
# =========================================================

@app.post("/api/auth/solicitar-recuperacao")
async def solicitar_recuperacao(
    dados: SolicitarRecuperacaoRequest,
    request: Request,
    _: None = Depends(validar_origem)
):
    """
    Solicita a recuperação de senha.

    A resposta não revela se o e-mail está cadastrado.
    """

    email = validar_email(dados.email)

    ip = (
        request.client.host
        if request.client
        else "desconhecido"
    )

    permitido = registrar_solicitacao_recuperacao(
        email,
        ip
    )

    if not permitido:
        raise HTTPException(
            status_code=429,
            detail=(
                "Limite de solicitações atingido. "
                "Tente novamente mais tarde."
            )
        )

    with conectar_banco() as conexao:
        usuario = conexao.execute(
            """
            SELECT id, email
            FROM usuarios
            WHERE email = ?
              AND ativo = 1
            """,
            (email,)
        ).fetchone()

    # A resposta será a mesma para contas existentes
    # e inexistentes.
    if usuario is not None:

        token = criar_token_recuperacao(
            usuario["id"]
        )

        try:
            await run_in_threadpool(
                enviar_email_recuperacao,
                usuario["email"],
                token
            )

        except Exception as erro:

            # Invalida o token caso o envio falhe.
            token_hash = gerar_hash_token(token)

            with conectar_banco() as conexao:
                conexao.execute(
                    """
                    DELETE FROM recuperacoes_senha
                    WHERE token_hash = ?
                    """,
                    (token_hash,)
                )

            # Não registra e-mail, senha ou token.
            logging.error(
                "Falha no envio de recuperação. Tipo: %s",
                type(erro).__name__
            )

    return {
        "sucesso": True,
        "mensagem": (
            "Se o endereço informado estiver cadastrado, "
            "você receberá um e-mail com as instruções "
            "para redefinir sua senha."
        )
    }


@app.post("/api/auth/redefinir-senha")
async def redefinir_senha(
    dados: RedefinirSenhaRequest,
    _: None = Depends(validar_origem)
):
    """
    Redefine a senha utilizando um token válido.

    O token é de uso único e as sessões anteriores
    do usuário são revogadas.
    """

    token = dados.token.strip()
    nova_senha = dados.nova_senha

    if not token or len(token) > 256:
        raise HTTPException(
            status_code=400,
            detail="Link de recuperação inválido ou expirado."
        )

    if len(nova_senha) < 12:
        raise HTTPException(
            status_code=400,
            detail="A senha precisa ter pelo menos 12 caracteres."
        )

    if len(nova_senha) > 128:
        raise HTTPException(
            status_code=400,
            detail="A senha não pode ultrapassar 128 caracteres."
        )

    token_hash = gerar_hash_token(token)

    agora = datetime.now(timezone.utc)

    agora_iso = agora.isoformat(timespec="seconds")

    with conectar_banco() as conexao:

        registro = conexao.execute(
            """
            SELECT
                token_hash,
                usuario_id,
                expira_em,
                usada_em
            FROM recuperacoes_senha
            WHERE token_hash = ?
            """,
            (token_hash,)
        ).fetchone()

        if (
            registro is None
            or registro["usada_em"] is not None
            or not verificar_hash_token(
                token,
                registro["token_hash"]
            )
        ):
            raise HTTPException(
                status_code=400,
                detail="Link de recuperação inválido ou expirado."
            )

        try:
            data_expiracao = datetime.fromisoformat(
                registro["expira_em"]
            )

            if data_expiracao.tzinfo is None:
                data_expiracao = data_expiracao.replace(
                    tzinfo=timezone.utc
                )

        except (ValueError, TypeError):
            raise HTTPException(
                status_code=400,
                detail="Link de recuperação inválido ou expirado."
            )

        if data_expiracao <= agora:
            raise HTTPException(
                status_code=400,
                detail="Link de recuperação inválido ou expirado."
            )

        usuario = conexao.execute(
            """
            SELECT id
            FROM usuarios
            WHERE id = ?
              AND ativo = 1
            """,
            (registro["usuario_id"],)
        ).fetchone()

        if usuario is None:
            raise HTTPException(
                status_code=400,
                detail="Não foi possível redefinir a senha."
            )

        # Gera o hash antes de atualizar o banco.
        senha_hash = gerar_hash_senha(
            nova_senha
        )

        # Consome o token de forma condicional.
        # Isso impede que o mesmo token seja utilizado
        # novamente em outra requisição.
        atualizacao_token = conexao.execute(
            """
            UPDATE recuperacoes_senha
            SET usada_em = ?
            WHERE token_hash = ?
              AND usada_em IS NULL
              AND expira_em > ?
            """,
            (
                agora_iso,
                token_hash,
                agora_iso
            )
        )

        if atualizacao_token.rowcount != 1:
            raise HTTPException(
                status_code=400,
                detail="Link de recuperação inválido ou expirado."
            )

        # Atualiza a senha do usuário.
        conexao.execute(
            """
            UPDATE usuarios
            SET senha_hash = ?
            WHERE id = ?
            """,
            (
                senha_hash,
                registro["usuario_id"]
            )
        )

        # Revoga todas as sessões anteriores.
        conexao.execute(
            """
            UPDATE sessoes
            SET revogada_em = ?
            WHERE usuario_id = ?
              AND revogada_em IS NULL
            """,
            (
                agora_iso,
                registro["usuario_id"]
            )
        )

        # Invalida outros tokens de recuperação.
        conexao.execute(
            """
            DELETE FROM recuperacoes_senha
            WHERE usuario_id = ?
              AND token_hash != ?
            """,
            (
                registro["usuario_id"],
                token_hash
            )
        )

    return {
        "sucesso": True,
        "mensagem": (
            "Senha redefinida com sucesso. "
            "Faça login com sua nova senha."
        )
    }


# =========================================================
# AUTENTICAÇÃO
# =========================================================

@app.post("/api/auth/login")
async def login(
    dados: LoginRequest,
    response: Response,
    origem_validada: bool = Depends(validar_origem)
):
    """
    Autentica o usuário e cria uma sessão.
    """

    email = validar_email(dados.email)

    if not dados.senha:

        raise HTTPException(
            status_code=400,
            detail="Informe a senha."
        )

    with conectar_banco() as conexao:

        usuario = conexao.execute(
            """
            SELECT
                id,
                nome,
                email,
                senha_hash,
                perfil,
                ativo
            FROM usuarios
            WHERE email = ?
            """,
            (email,)
        ).fetchone()

    if (
        usuario is None
        or not usuario["ativo"]
        or not verificar_senha(
            dados.senha,
            usuario["senha_hash"]
        )
    ):

        raise HTTPException(
            status_code=401,
            detail="E-mail ou senha inválidos."
        )

    dados_sessao = criar_sessao(
        usuario["id"]
    )

    configurar_cookies(
        response,
        dados_sessao
    )

    return {
        "sucesso": True,
        "mensagem": "Login realizado com sucesso.",
        "usuario": obter_dados_usuario(
            dict(usuario)
        )
    }


@app.get("/api/auth/me")
async def usuario_logado(
    request: Request,
    usuario: dict = Depends(obter_usuario_atual)
):
    """
    Retorna os dados da sessão atual e o token CSRF.

    O frontend utiliza esse endpoint ao iniciar
    para verificar se existe uma sessão válida.
    """

    token_csrf = request.cookies.get(
        COOKIE_CSRF
    )

    if (
        not token_csrf
        or not verificar_hash_token(
            token_csrf,
            usuario["csrf_token_hash"]
        )
    ):

        raise HTTPException(
            status_code=403,
            detail="Token de segurança inválido."
        )

    return {
        "autenticado": True,
        "usuario": obter_dados_usuario(usuario),
        "csrf_token": token_csrf
    }


@app.post("/api/auth/logout")
async def logout(
    request: Request,
    response: Response,
    usuario: dict = Depends(exigir_autenticacao_csrf)
):
    """
    Encerra a sessão atual.
    """

    token_sessao = request.cookies.get(
        COOKIE_SESSAO
    )

    revogar_sessao(
        token_sessao
    )

    limpar_cookies(response)

    return {
        "sucesso": True,
        "mensagem": "Sessão encerrada."
    }


# =========================================================
# GERENCIAMENTO DE USUÁRIOS
# =========================================================

@app.post("/api/usuarios")
async def criar_usuario(
    dados: CriarUsuarioRequest,
    usuario: dict = Depends(exigir_autenticacao_csrf)
):
    """
    Cria uma conta de usuário.

    Somente o administrador pode criar contas.
    """

    if usuario["perfil"] != "admin":

        raise HTTPException(
            status_code=403,
            detail="Você não tem permissão para criar usuários."
        )

    nome = dados.nome.strip()
    email = validar_email(dados.email)

    if len(nome) < 2:

        raise HTTPException(
            status_code=400,
            detail="Informe um nome válido."
        )

    if len(dados.senha) < 12:

        raise HTTPException(
            status_code=400,
            detail=(
                "A senha precisa ter pelo menos "
                "12 caracteres."
            )
        )

    usuario_id = str(uuid.uuid4())

    senha_hash = gerar_hash_senha(
        dados.senha
    )

    agora = datetime.now(
        timezone.utc
    ).isoformat(timespec="seconds")

    try:

        with conectar_banco() as conexao:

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
                nome,
                email,
                senha_hash,
                "usuario",
                1,
                agora
            ))

    except sqlite3.IntegrityError:

        raise HTTPException(
            status_code=409,
            detail="Já existe uma conta com esse e-mail."
        )

    return {
        "sucesso": True,
        "mensagem": "Usuário criado com sucesso.",
        "usuario": {
            "id": usuario_id,
            "nome": nome,
            "email": email,
            "perfil": "usuario"
        }
    }



# =========================================================
# CADASTRO PÚBLICO DE USUÁRIOS
# =========================================================

@app.post("/api/auth/registrar")
async def registrar_usuario():
    raise HTTPException(
        status_code=404,
        detail="Cadastro p?blico desativado."
    )


# =========================================================
# ANALISAR ARQUIVO E SUGERIR MAPEAMENTO
# =========================================================

@app.post("/api/analisar")
async def analisar_arquivo_api(
    arquivo: UploadFile = File(...),
    usuario: dict = Depends(exigir_autenticacao_csrf)
):

    nome_arquivo = Path(
        arquivo.filename or ""
    ).name

    validar_arquivo(nome_arquivo)

    try:

        conteudo = await arquivo.read()

        if not conteudo:

            raise HTTPException(
                status_code=400,
                detail="O arquivo enviado está vazio."
            )

        resultado = await run_in_threadpool(
            analisar_arquivo,
            conteudo,
            nome_arquivo
        )

        if not isinstance(resultado, dict):

            raise ValueError(
                "Não foi possível analisar a estrutura do arquivo."
            )

        abas = resultado.get("abas")

        if not isinstance(abas, list) or not abas:

            raise ValueError(
                "Nenhuma aba com estrutura válida foi encontrada."
            )

        return {
            "sucesso": True,
            "analise": resultado,
            "mensagem": (
                "Arquivo analisado com sucesso. "
                "Confira as sugestões de mapeamento."
            )
        }

    except ValueError as erro:

        raise HTTPException(
            status_code=400,
            detail=str(erro)
        )

    except HTTPException:
        raise

    except Exception:

        raise HTTPException(
            status_code=500,
            detail="Ocorreu um erro ao analisar o arquivo."
        )

    finally:

        await arquivo.close()


# =========================================================
# PROCESSAR NOVO EXTRATO COM MAPEAMENTO
# =========================================================

@app.post("/api/processar")
async def processar_arquivo(
    arquivo: UploadFile = File(...),
    mapeamento: str = Form(...),
    usuario: dict = Depends(exigir_autenticacao_csrf)
):

    nome_arquivo = Path(
        arquivo.filename or ""
    ).name

    validar_arquivo(nome_arquivo)

    pasta_base_usuario = (
        USUARIOS_DIR / usuario["id"]
    )

    pasta_base_usuario.mkdir(
        parents=True,
        exist_ok=True
    )

    try:

        # ---------------------------------------------
        # VALIDAR MAPEAMENTO RECEBIDO
        # ---------------------------------------------

        try:

            dados_mapeamento = json.loads(mapeamento)

        except (json.JSONDecodeError, TypeError):

            raise ValueError(
                "O mapeamento enviado não contém um JSON válido."
            )

        if not isinstance(dados_mapeamento, dict):

            raise ValueError(
                "O mapeamento das colunas é inválido."
            )

        campos_obrigatorios = {
            "aba",
            "linha_cabecalho",
            "data"
        }

        if not campos_obrigatorios.issubset(
            dados_mapeamento.keys()
        ):

            raise ValueError(
                "O mapeamento não contém todos os campos obrigatórios."
            )

        # ---------------------------------------------
        # VALIDAR ABA E LINHA DO CABEÇALHO
        # ---------------------------------------------

        try:

            indice_aba = int(dados_mapeamento["aba"])

            linha_cabecalho = int(
                dados_mapeamento["linha_cabecalho"]
            )

            indice_data = int(dados_mapeamento["data"])

        except (ValueError, TypeError):

            raise ValueError(
                "Os índices da aba, do cabeçalho ou da data são inválidos."
            )

        if indice_aba < 0:

            raise ValueError(
                "A aba selecionada é inválida."
            )

        if linha_cabecalho < 1:

            raise ValueError(
                "A linha do cabeçalho deve ser igual ou maior que 1."
            )

        if indice_data < 0:

            raise ValueError(
                "A coluna de data selecionada é inválida."
            )

        # ---------------------------------------------
        # VALIDAR MODO DE VALOR
        # ---------------------------------------------

        indice_valor = dados_mapeamento.get("valor")
        indice_recebido = dados_mapeamento.get("recebido")
        indice_pago = dados_mapeamento.get("pago")

        if indice_valor is not None:

            try:
                dados_mapeamento["valor"] = int(indice_valor)

            except (ValueError, TypeError):

                raise ValueError(
                    "A coluna de valor selecionada é inválida."
                )

            if dados_mapeamento["valor"] < 0:

                raise ValueError(
                    "A coluna de valor selecionada é inválida."
                )

            dados_mapeamento["recebido"] = None
            dados_mapeamento["pago"] = None
            dados_mapeamento["modo_valor"] = "unico"

        else:

            if indice_recebido is None and indice_pago is None:

                raise ValueError(
                    "Selecione uma coluna de valor, "
                    "ou uma coluna de recebimentos ou pagamentos."
                )

            for campo in ("recebido", "pago"):

                indice = dados_mapeamento.get(campo)

                if indice is not None:

                    try:
                        indice = int(indice)

                    except (ValueError, TypeError):

                        raise ValueError(
                            f"A coluna de {campo} selecionada é inválida."
                        )

                    if indice < 0:

                        raise ValueError(
                            f"A coluna de {campo} selecionada é inválida."
                        )

                    dados_mapeamento[campo] = indice

            if (
                dados_mapeamento.get("recebido") is not None
                and dados_mapeamento.get("pago") is not None
                and dados_mapeamento["recebido"]
                == dados_mapeamento["pago"]
            ):

                raise ValueError(
                    "As colunas de recebimento e pagamento "
                    "não podem ser iguais."
                )

            dados_mapeamento["valor"] = None
            dados_mapeamento["modo_valor"] = "separado"

        dados_mapeamento["aba"] = indice_aba
        dados_mapeamento["linha_cabecalho"] = linha_cabecalho
        dados_mapeamento["data"] = indice_data

        # ---------------------------------------------
        # LER ARQUIVO
        # ---------------------------------------------

        conteudo = await arquivo.read()

        if not conteudo:

            raise ValueError(
                "O arquivo enviado está vazio."
            )

        # ---------------------------------------------
        # PROCESSAR NA PASTA DO USUÁRIO
        # ---------------------------------------------

        resultado = await run_in_threadpool(
            processar_extrato,
            conteudo,
            nome_arquivo,
            pasta_base_usuario,
            dados_mapeamento
        )

        if not resultado.get("sucesso"):

            raise ValueError(
                "Não foi possível processar o extrato."
            )

        # ---------------------------------------------
        # REGISTRAR NO BANCO DE DADOS
        # ---------------------------------------------

        try:

            registrar_extrato(
                resultado,
                usuario["id"]
            )

        except Exception:

            pasta_gerada = (
                pasta_base_usuario / resultado["job_id"]
            ).resolve()

            if pasta_gerada.parent == pasta_base_usuario.resolve():

                shutil.rmtree(
                    pasta_gerada,
                    ignore_errors=True
                )

            raise

        # ---------------------------------------------
        # RETORNAR RESULTADO AO FRONTEND
        # ---------------------------------------------

        return {
            "sucesso": resultado["sucesso"],
            "job_id": resultado["job_id"],
            "arquivo": resultado["nome_saida"],
            "nome_original": resultado["nome_original"],
            "movimentacoes": resultado["movimentacoes"],
            "recebimentos": resultado["recebimentos"],
            "total_recebido": resultado["total_recebido"],
            "total_pago": resultado["total_pago"],
            "saldo": resultado["saldo"],
            "linhas_ignoradas": resultado["linhas_ignoradas"],
            "mensagem": "Extrato processado com sucesso."
        }

    except ValueError as erro:

        raise HTTPException(
            status_code=400,
            detail=str(erro)
        )

    except HTTPException:
        raise

    except Exception:

        raise HTTPException(
            status_code=500,
            detail="Ocorreu um erro ao processar o extrato."
        )

    finally:

        await arquivo.close()


# =========================================================
# LISTAR HISTÓRICO DE EXTRATOS
# =========================================================

@app.get("/api/extratos")
async def listar_extratos(
    usuario: dict = Depends(obter_usuario_atual)
):

    with conectar_banco() as conexao:

        resultados = conexao.execute("""
            SELECT
                job_id,
                nome_original,
                nome_saida,
                data_importacao,
                movimentacoes,
                recebimentos,
                total_recebido,
                total_pago,
                saldo
            FROM extratos
            WHERE usuario_id = ?
            ORDER BY data_importacao DESC
        """, (
            usuario["id"],
        )).fetchall()

    return {
        "extratos": [
            dict(resultado)
            for resultado in resultados
        ],
        "total": len(resultados)
    }


# =========================================================
# CONSULTAR MOVIMENTAÇÕES DE UM EXTRATO
# =========================================================

@app.get("/api/extratos/{job_id}")
async def consultar_extrato(
    job_id: str,
    usuario: dict = Depends(obter_usuario_atual)
):

    resultado = buscar_extrato(
        job_id,
        usuario["id"]
    )

    if resultado is None:

        raise HTTPException(
            status_code=404,
            detail="Extrato não encontrado."
        )

    movimentacoes = json.loads(
        resultado["registros"]
    )

    return {
        "job_id": job_id,
        "movimentacoes": movimentacoes,
        "total": len(movimentacoes)
    }


# =========================================================
# BAIXAR PLANILHA ORGANIZADA
# =========================================================

@app.get("/api/download/{job_id}")
async def baixar_planilha(
    job_id: str,
    usuario: dict = Depends(obter_usuario_atual)
):

    resultado = buscar_extrato(
        job_id,
        usuario["id"]
    )

    if resultado is None:

        raise HTTPException(
            status_code=404,
            detail="Extrato não encontrado."
        )

    pasta = obter_pasta_extrato(
        job_id,
        usuario["id"],
        permitir_legado=(
            usuario["perfil"] == "admin"
        )
    )

    caminho = pasta / "extrato_organizado.xlsx"

    if not caminho.is_file():

        raise HTTPException(
            status_code=404,
            detail="A planilha não foi encontrada."
        )

    return FileResponse(
        path=caminho,
        filename=resultado["nome_saida"],
        media_type=(
            "application/vnd.openxmlformats-officedocument."
            "spreadsheetml.sheet"
        )
    )


# =========================================================
# BAIXAR ARQUIVO ORIGINAL
# =========================================================

@app.get("/api/download/original/{job_id}")
async def baixar_original(
    job_id: str,
    usuario: dict = Depends(obter_usuario_atual)
):

    resultado = buscar_extrato(
        job_id,
        usuario["id"]
    )

    if resultado is None:

        raise HTTPException(
            status_code=404,
            detail="Extrato não encontrado."
        )

    pasta = obter_pasta_extrato(
        job_id,
        usuario["id"],
        permitir_legado=(
            usuario["perfil"] == "admin"
        )
    )

    extensao = Path(
        resultado["nome_original"]
    ).suffix.lower()

    caminho = pasta / f"original{extensao}"

    if not caminho.is_file():

        # Compatibilidade com arquivos antigos.
        caminho = pasta / "original.csv"

    if not caminho.is_file():

        raise HTTPException(
            status_code=404,
            detail="O arquivo original não foi encontrado."
        )

    return FileResponse(
        path=caminho,
        filename=resultado["nome_original"],
        media_type="application/octet-stream"
    )


# =========================================================
# EXCLUIR EXTRATO E ARQUIVOS ASSOCIADOS
# =========================================================

@app.delete("/api/extratos/{job_id}")
async def excluir_extrato(
    job_id: str,
    usuario: dict = Depends(exigir_autenticacao_csrf)
):

    resultado = buscar_extrato(
        job_id,
        usuario["id"]
    )

    if resultado is None:

        raise HTTPException(
            status_code=404,
            detail="Extrato não encontrado."
        )

    pasta = obter_pasta_extrato(
        job_id,
        usuario["id"],
        permitir_legado=(
            usuario["perfil"] == "admin"
        )
    )

    with conectar_banco() as conexao:

        conexao.execute(
            """
            DELETE FROM extratos
            WHERE job_id = ?
              AND usuario_id = ?
            """,
            (
                job_id,
                usuario["id"]
            )
        )

    shutil.rmtree(
        pasta,
        ignore_errors=True
    )

    return {
        "sucesso": True,
        "mensagem": "Extrato e arquivos associados excluídos."
    }


# =========================================================
# FRONTEND E ARQUIVOS EST?TICOS
# =========================================================

FRONTEND_DIR = PROJECT_DIR / "frontend"

app.mount(
    "/",
    StaticFiles(directory=FRONTEND_DIR, html=True),
    name="frontend"
)
