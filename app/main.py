import json
import shutil
import sqlite3
import uuid

from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from fastapi import (
    FastAPI,
    File,
    Form,
    HTTPException,
    Request,
    UploadFile
)

from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.services.processador import (
    analisar_arquivo,
    processar_extrato
)


# =========================================================
# CAMINHOS DO PROJETO
# =========================================================

BASE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = BASE_DIR.parent

DADOS_DIR = PROJECT_DIR / "dados"
ARMAZENAMENTO_DIR = DADOS_DIR / "extratos"
BANCO_DADOS = DADOS_DIR / "extratos.db"

DADOS_DIR.mkdir(parents=True, exist_ok=True)
ARMAZENAMENTO_DIR.mkdir(parents=True, exist_ok=True)

FORMATOS_PERMITIDOS = {".csv", ".xlsx", ".xls"}


# =========================================================
# CONFIGURAÇÃO DO FASTAPI
# =========================================================

app = FastAPI(
    title="Organizador de Extratos",
    description=(
        "Sistema para processamento e organização "
        "de extratos bancários."
    ),
    version="2.0.0"
)

app.mount(
    "/static",
    StaticFiles(directory=BASE_DIR / "static"),
    name="static"
)

templates = Jinja2Templates(
    directory=BASE_DIR / "templates"
)


# =========================================================
# BANCO DE DADOS
# =========================================================

@contextmanager
def conectar_banco():

    conexao = sqlite3.connect(BANCO_DADOS)
    conexao.row_factory = sqlite3.Row

    try:
        yield conexao
        conexao.commit()

    except Exception:
        conexao.rollback()
        raise

    finally:
        conexao.close()


def inicializar_banco():

    with conectar_banco() as conexao:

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


def buscar_extrato(job_id: str):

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
            """,
            (job_id,)
        ).fetchone()


def obter_pasta_extrato(job_id: str) -> Path:
    """
    Retorna a pasta de um extrato usando seu identificador.
    O identificador precisa ser um UUID válido.
    """

    try:
        uuid.UUID(job_id)

    except (ValueError, TypeError, AttributeError):

        raise HTTPException(
            status_code=404,
            detail="Extrato não encontrado."
        )

    pasta = (ARMAZENAMENTO_DIR / job_id).resolve()

    if pasta.parent != ARMAZENAMENTO_DIR.resolve():

        raise HTTPException(
            status_code=404,
            detail="Extrato não encontrado."
        )

    return pasta


def registrar_extrato(resultado: dict):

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
                registros
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (

            resultado["job_id"],

            resultado["nome_original"],

            resultado["nome_saida"],

            datetime.now().astimezone().isoformat(
                timespec="seconds"
            ),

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
            )

        ))


# =========================================================
# PÁGINA PRINCIPAL
# =========================================================

@app.get("/")
async def inicio(request: Request):

    arquivo_css = BASE_DIR / "static" / "css" / "style.css"
    arquivo_js = BASE_DIR / "static" / "js" / "script.js"

    versao_css = arquivo_css.stat().st_mtime_ns
    versao_js = arquivo_js.stat().st_mtime_ns

    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "versao_css": versao_css,
            "versao_js": versao_js
        },
        headers={
            "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
            "Pragma": "no-cache",
            "Expires": "0"
        }
    )


# =========================================================
# ANALISAR ARQUIVO E SUGERIR MAPEAMENTO
# =========================================================

@app.post("/api/analisar")
async def analisar_arquivo_api(
    arquivo: UploadFile = File(...)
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
    mapeamento: str = Form(...)
):

    nome_arquivo = Path(
        arquivo.filename or ""
    ).name

    validar_arquivo(nome_arquivo)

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
        # PROCESSAR EXTRATO
        # ---------------------------------------------

        resultado = await run_in_threadpool(
            processar_extrato,
            conteudo,
            nome_arquivo,
            ARMAZENAMENTO_DIR,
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

            registrar_extrato(resultado)

        except Exception:

            pasta = obter_pasta_extrato(
                resultado["job_id"]
            )

            shutil.rmtree(
                pasta,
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
async def listar_extratos():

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
            ORDER BY data_importacao DESC
        """).fetchall()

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
async def consultar_extrato(job_id: str):

    resultado = buscar_extrato(job_id)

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
async def baixar_planilha(job_id: str):

    resultado = buscar_extrato(job_id)

    if resultado is None:

        raise HTTPException(
            status_code=404,
            detail="Extrato não encontrado."
        )

    pasta = obter_pasta_extrato(job_id)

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
async def baixar_original(job_id: str):

    resultado = buscar_extrato(job_id)

    if resultado is None:

        raise HTTPException(
            status_code=404,
            detail="Extrato não encontrado."
        )

    pasta = obter_pasta_extrato(job_id)

    extensao = Path(
        resultado["nome_original"]
    ).suffix.lower()

    caminho = pasta / f"original{extensao}"

    if not caminho.is_file():

        # Compatibilidade com extratos importados anteriormente.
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
async def excluir_extrato(job_id: str):

    resultado = buscar_extrato(job_id)

    if resultado is None:

        raise HTTPException(
            status_code=404,
            detail="Extrato não encontrado."
        )

    pasta = obter_pasta_extrato(job_id)

    with conectar_banco() as conexao:

        conexao.execute(
            """
            DELETE FROM extratos
            WHERE job_id = ?
            """,
            (job_id,)
        )

    shutil.rmtree(
        pasta,
        ignore_errors=True
    )

    return {
        "sucesso": True,
        "mensagem": "Extrato e arquivos associados excluídos."
    }
