
import shutil
import uuid

from pathlib import Path

import organizar_extrato


FORMATOS_PERMITIDOS = {".csv", ".xlsx", ".xls"}


def analisar_arquivo(
    conteudo: bytes,
    nome_arquivo: str
) -> dict:
    """
    Analisa o arquivo enviado e identifica possíveis colunas,
    cabeçalhos e movimentações para sugerir um mapeamento.
    """

    extensao = Path(nome_arquivo).suffix.lower()

    if extensao not in FORMATOS_PERMITIDOS:
        raise ValueError(
            "Formato inválido. Envie um arquivo CSV, XLSX ou XLS."
        )

    if not conteudo:
        raise ValueError("O arquivo enviado está vazio.")

    return organizar_extrato.analisar_arquivo(
        conteudo,
        nome_arquivo
    )


def processar_extrato(
    conteudo: bytes,
    nome_arquivo: str,
    pasta_armazenamento: Path,
    mapeamento: dict
) -> dict:
    """
    Processa um extrato bancário CSV, XLSX ou XLS.

    Utiliza o mapeamento confirmado pelo usuário para
    interpretar as colunas do arquivo.
    """

    extensao = Path(nome_arquivo).suffix.lower()

    if extensao not in FORMATOS_PERMITIDOS:
        raise ValueError(
            "Formato inválido. Envie um arquivo CSV, XLSX ou XLS."
        )

    if not conteudo:
        raise ValueError("O arquivo enviado está vazio.")

    if not isinstance(mapeamento, dict):
        raise ValueError("O mapeamento das colunas é inválido.")

    job_id = str(uuid.uuid4())

    pasta_extrato = pasta_armazenamento / job_id
    pasta_extrato.mkdir(parents=True, exist_ok=True)

    arquivo_original = pasta_extrato / f"original{extensao}"
    arquivo_saida = pasta_extrato / "extrato_organizado.xlsx"

    try:
        # Salva o arquivo original.
        arquivo_original.write_bytes(conteudo)

        # Lê os dados conforme o mapeamento confirmado.
        registros, ignoradas = organizar_extrato.ler_arquivo_mapeado(
            conteudo,
            nome_arquivo,
            mapeamento
        )

        if not registros:
            raise ValueError(
                "Nenhuma movimentação válida foi encontrada. "
                "Verifique o mapeamento das colunas."
            )

        # Gera a planilha organizada.
        qtd_recebidos, qtd_total = organizar_extrato.gerar_planilha(
            registros,
            arquivo_saida
        )

        # Calcula os indicadores financeiros.
        total_recebido = sum(
            registro["recebido"] or 0
            for registro in registros
        )

        total_pago = sum(
            registro["pago"] or 0
            for registro in registros
        )

        saldo = total_recebido - total_pago

        # Prepara os registros para o frontend.
        movimentacoes = [
            {
                "data": registro["data"].strftime("%d/%m/%Y"),
                "hora": registro["hora"].strftime("%H:%M"),
                "tipo": registro["tipo"],
                "nome": registro["nome"],
                "forma": registro["forma"],
                "recebido": registro["recebido"],
                "pago": registro["pago"],
            }
            for registro in registros
        ]

        return {
            "job_id": job_id,
            "pasta": str(pasta_extrato),
            "arquivo_original": str(arquivo_original),
            "arquivo": str(arquivo_saida),
            "nome_original": Path(nome_arquivo).name,
            "nome_saida": "extrato_organizado.xlsx",
            "movimentacoes": qtd_total,
            "recebimentos": qtd_recebidos,
            "total_recebido": total_recebido,
            "total_pago": total_pago,
            "saldo": saldo,
            "linhas_ignoradas": ignoradas,
            "registros": movimentacoes,
            "sucesso": True
        }

    except Exception:
        shutil.rmtree(pasta_extrato, ignore_errors=True)
        raise


def processar_csv(
    conteudo: bytes,
    nome_arquivo: str,
    pasta_armazenamento: Path
) -> dict:
    """
    Mantém compatibilidade com a função antiga.

    Realiza a análise automática e utiliza o mapeamento
    sugerido para processar o arquivo.
    """

    analise = analisar_arquivo(
        conteudo,
        nome_arquivo
    )

    indice_aba = analise["aba_sugerida"]

    aba = next(
        (
            item
            for item in analise["abas"]
            if item["indice"] == indice_aba
        ),
        None
    )

    if aba is None:
        raise ValueError(
            "Não foi possível localizar a aba sugerida."
        )

    mapeamento = dict(
        analise["mapeamento_sugerido"]
    )

    mapeamento["aba"] = indice_aba
    mapeamento["linha_cabecalho"] = aba["linha_cabecalho"]

    return processar_extrato(
        conteudo,
        nome_arquivo,
        pasta_armazenamento,
        mapeamento
    )