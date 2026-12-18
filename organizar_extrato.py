
"""
Organizador de Extratos Bancários.

Formatos de entrada:
    CSV, XLSX e XLS.

Funções principais:
    analisar_arquivo()
        Analisa o arquivo, identifica abas, cabeçalhos,
        sugere mapeamentos e retorna uma prévia.

    ler_arquivo_mapeado()
        Lê o arquivo utilizando o mapeamento confirmado
        pelo usuário.

    ler_extrato()
        Mantém a compatibilidade com o CSV antigo.

    gerar_planilha()
        Gera o Excel organizado com três abas:
        Recebidos, Extrato completo e Resumo.
"""

import csv
import re
import shutil
import sys
import unicodedata
import zipfile

from datetime import date, datetime, time, timedelta
from io import BytesIO, StringIO
from pathlib import Path

import xlrd

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter


# ============================================================
# CONFIGURAÇÕES
# ============================================================

PASTA_PROJETO = Path(__file__).resolve().parent

PASTAS_BUSCA = [
    PASTA_PROJETO / "extrato-csv",
    PASTA_PROJETO
]

ARQUIVO_SAIDA = PASTA_PROJETO / "extrato_organizado.xlsx"

CABECALHO = [
    "Data",
    "Hora",
    "Origem/Destino",
    "Nome do pagador/recebedor",
    "Forma de pagamento",
    "Valor recebido",
    "Valor pago",
]

FONTE = "Arial"

FORMATO_MOEDA = '"R$" #,##0.00'
FORMATO_DATA = "dd/mm/yyyy"
FORMATO_HORA = "hh:mm"


# ============================================================
# SINÔNIMOS PARA IDENTIFICAÇÃO AUTOMÁTICA DAS COLUNAS
# ============================================================

SINONIMOS = {
    "data": [
        "data",
        "data da transacao",
        "data da movimentacao",
        "data movimento",
        "data lancamento",
        "dt transacao",
        "dt movimento",
        "dia"
    ],

    "hora": [
        "hora",
        "horario",
        "hora da transacao",
        "hora da movimentacao",
        "horario da transacao"
    ],

    "tipo": [
        "tipo",
        "tipo de transacao",
        "tipo de movimentacao",
        "operacao",
        "descricao",
        "historico",
        "historico da transacao",
        "detalhamento"
    ],

    "nome": [
        "nome",
        "favorecido",
        "beneficiario",
        "pagador",
        "recebedor",
        "origem",
        "destino",
        "contraparte",
        "nome do pagador",
        "nome do recebedor",
        "nome favorecido",
        "cliente"
    ],

    "forma": [
        "forma",
        "forma de pagamento",
        "meio de pagamento",
        "metodo de pagamento",
        "tipo de pagamento"
    ],

    "valor": [
        "valor",
        "valor da transacao",
        "valor da movimentacao",
        "valor total",
        "quantia",
        "montante"
    ],

    "recebido": [
        "recebido",
        "valor recebido",
        "entrada",
        "credito",
        "creditos",
        "valor credito",
        "valor de credito"
    ],

    "pago": [
        "pago",
        "valor pago",
        "saida",
        "debito",
        "debitos",
        "valor debito",
        "valor de debito",
        "despesa"
    ],
}


# ============================================================
# NORMALIZAÇÃO DE TEXTOS
# ============================================================

def normalizar_texto(valor):
    """
    Remove acentos, caracteres especiais e diferenças
    entre letras maiúsculas e minúsculas.
    """

    if valor is None:
        return ""

    texto = str(valor).strip().lower()

    texto = unicodedata.normalize("NFKD", texto)

    texto = "".join(
        caractere
        for caractere in texto
        if not unicodedata.combining(caractere)
    )

    texto = re.sub(r"[^a-z0-9]+", " ", texto)

    return " ".join(texto.split())



def _pontuar_cabecalho(cabecalho):
    """
    Compara os nomes das colunas com os sinônimos conhecidos.

    Prioriza correspondências exatas e considera todas as
    possibilidades antes de escolher o índice de cada campo.
    """

    normalizados = [
        normalizar_texto(coluna)
        for coluna in cabecalho
    ]

    mapeamento = {}

    for campo, sinonimos in SINONIMOS.items():

        candidatos = []

        for indice, nome in enumerate(normalizados):

            if not nome:
                continue

            melhor_pontuacao = 0

            for sinonimo in sinonimos:

                if nome == sinonimo:
                    melhor_pontuacao = 3
                    break

                if campo != "valor" and sinonimo in nome:
                    melhor_pontuacao = max(
                        melhor_pontuacao,
                        1
                    )

            if melhor_pontuacao > 0:
                candidatos.append(
                    (melhor_pontuacao, indice)
                )

        if candidatos:

            candidatos.sort(
                key=lambda item: item[0],
                reverse=True
            )

            mapeamento[campo] = candidatos[0][1]

    pontuacao = 0

    if "data" in mapeamento:
        pontuacao += 3

    if "valor" in mapeamento:
        pontuacao += 3

    if "recebido" in mapeamento or "pago" in mapeamento:
        pontuacao += 3

    if "tipo" in mapeamento:
        pontuacao += 2

    if "nome" in mapeamento:
        pontuacao += 1

    if "hora" in mapeamento:
        pontuacao += 1

    return pontuacao, mapeamento



# ============================================================
# LEITURA DE CSV
# ============================================================

def _decodificar_csv(conteudo):
    """
    Tenta identificar a codificação do arquivo CSV.
    """

    codificacoes = (
        "utf-8-sig",
        "cp1252",
        "latin-1"
    )

    for codificacao in codificacoes:

        try:
            return conteudo.decode(codificacao)

        except UnicodeDecodeError:
            continue

    raise ValueError(
        "Não foi possível identificar a codificação do CSV."
    )


def _quebrar_linha(linha):
    """
    Divide uma linha CSV em colunas.

    Também trata arquivos antigos em que toda a linha
    está envolvida por aspas.
    """

    texto = linha.strip()

    if (
        texto.startswith('"')
        and texto.endswith('"')
        and len(texto) >= 2
    ):
        texto = texto[1:-1]
        texto = texto.replace('""', '"')

    return next(
        csv.reader(
            [texto],
            delimiter=";"
        )
    )



def _ler_csv(conteudo):
    """
    Lê CSVs convencionais e arquivos com uma tabela CSV
    interna armazenada na primeira coluna de um CSV externo.
    """

    texto = _decodificar_csv(conteudo)

    if not texto.strip():
        raise ValueError("O arquivo CSV está vazio.")

    # ========================================================
    # 1. TENTATIVA DE LEITURA DO CSV COM DUAS CAMADAS
    # ========================================================

    try:

        linhas_externas = list(
            csv.reader(
                StringIO(texto),
                delimiter=";"
            )
        )

        linhas_externas = [
            linha
            for linha in linhas_externas
            if linha and any(campo.strip() for campo in linha)
        ]

        if linhas_externas:

            primeira_coluna = linhas_externas[0][0]

            cabecalho_interno = next(
                csv.reader(
                    StringIO(primeira_coluna),
                    delimiter=","
                )
            )

            cabecalho_normalizado = [
                normalizar_texto(campo)
                for campo in cabecalho_interno
            ]

            colunas_obrigatorias = {
                "data",
                "hora",
                "tipo",
                "valor"
            }

            formato_aninhado = (
                colunas_obrigatorias.issubset(
                    set(cabecalho_normalizado)
                )
                and len(cabecalho_interno) >= 4
            )

            # As colunas auxiliares podem conter nomes no cabeçalho,
            # mas precisam estar vazias em todas as linhas de dados.
            if formato_aninhado:

                for linha_externa in linhas_externas[1:]:

                    if any(
                        campo.strip()
                        for campo in linha_externa[1:]
                    ):
                        formato_aninhado = False
                        break

            if formato_aninhado:

                tabela = []

                for linha_externa in linhas_externas:

                    campo_interno = linha_externa[0].strip()

                    if not campo_interno:
                        continue

                    campos_internos = next(
                        csv.reader(
                            StringIO(campo_interno),
                            delimiter=","
                        )
                    )

                    campos_internos = [
                        campo.strip() if campo is not None else ""
                        for campo in campos_internos
                    ]

                    if any(campos_internos):
                        tabela.append(campos_internos)

                if tabela:
                    return [
                        {
                            "nome": "Arquivo CSV",
                            "linhas": tabela
                        }
                    ]

    except (csv.Error, StopIteration, ValueError):
        pass

    # ========================================================
    # 2. LEITURA CONVENCIONAL
    # ========================================================

    amostra = "\n".join(
        linha
        for linha in texto.splitlines()
        if linha.strip()
    )[:10000]

    try:

        delimitador = csv.Sniffer().sniff(
            amostra,
            delimiters=";,\t|"
        ).delimiter

    except csv.Error:

        delimitador = ";"

    tabela = []

    leitor = csv.reader(
        StringIO(texto),
        delimiter=delimitador
    )

    for campos in leitor:

        if not campos:
            continue

        # Compatibilidade com arquivos em que a linha
        # inteira está dentro de um único campo entre aspas.
        if len(campos) == 1 and delimitador in campos[0]:

            campos = next(
                csv.reader(
                    [campos[0]],
                    delimiter=delimitador
                )
            )

        campos = [
            campo.strip() if campo is not None else ""
            for campo in campos
        ]

        if any(campos):
            tabela.append(campos)

    return [
        {
            "nome": "Arquivo CSV",
            "linhas": tabela
        }
    ]
# ============================================================
# LEITURA DE XLSX
# ============================================================

def _ler_xlsx(conteudo):
    """
    Lê todas as abas de um arquivo XLSX.
    """

    try:

        arquivo = load_workbook(
            BytesIO(conteudo),
            read_only=True,
            data_only=True
        )

    except Exception as erro:

        raise ValueError(
            "Não foi possível abrir o arquivo XLSX."
        ) from erro

    abas = []

    try:

        for planilha in arquivo.worksheets:

            linhas = [
                list(linha)
                for linha in planilha.iter_rows(
                    values_only=True
                )
            ]

            abas.append({
                "nome": planilha.title,
                "linhas": linhas
            })

    finally:

        arquivo.close()

    return abas


# ============================================================
# LEITURA DE XLS
# ============================================================

def _ler_xls(conteudo):
    """
    Lê todas as abas de um arquivo XLS.
    """

    try:

        arquivo = xlrd.open_workbook(
            file_contents=conteudo
        )

    except Exception as erro:

        raise ValueError(
            "Não foi possível abrir o arquivo XLS."
        ) from erro

    abas = []

    for planilha in arquivo.sheets():

        linhas = []

        for indice in range(planilha.nrows):

            linha = []

            for coluna in range(planilha.ncols):

                valor = planilha.cell_value(
                    indice,
                    coluna
                )

                tipo_celula = planilha.cell_type(
                    indice,
                    coluna
                )

                # Converte datas do Excel antigo.
                if tipo_celula == xlrd.XL_CELL_DATE:

                    valor = xlrd.xldate_as_datetime(
                        valor,
                        arquivo.datemode
                    )

                elif tipo_celula == xlrd.XL_CELL_EMPTY:

                    valor = None

                linha.append(valor)

            linhas.append(linha)

        abas.append({
            "nome": planilha.name,
            "linhas": linhas
        })

    return abas


# ============================================================
# IDENTIFICAÇÃO DO FORMATO
# ============================================================

def _carregar_arquivo(conteudo, nome_arquivo):
    """
    Direciona o arquivo para o leitor correspondente.
    """

    if not conteudo:
        raise ValueError(
            "O arquivo enviado está vazio."
        )

    extensao = Path(nome_arquivo).suffix.lower()

    if extensao == ".csv":
        return _ler_csv(conteudo)

    if extensao == ".xlsx":
        return _ler_xlsx(conteudo)

    if extensao == ".xls":
        return _ler_xls(conteudo)

    raise ValueError(
        "Formato não suportado. "
        "Envie um arquivo CSV, XLSX ou XLS."
    )


# ============================================================
# PRÉVIA DOS DADOS
# ============================================================

def _valor_para_json(valor):
    """
    Converte valores para formatos que podem ser enviados
    pela API como JSON.
    """

    if isinstance(valor, (datetime, date, time)):
        return valor.isoformat()

    if valor is None:
        return ""

    return str(valor)


def _analisar_aba(aba, indice_aba):
    """
    Procura a linha com maior probabilidade de ser
    o cabeçalho da tabela.
    """

    linhas = aba["linhas"]

    melhor = {
        "pontuacao": -1,
        "linha_cabecalho": 0,
        "mapeamento": {}
    }

    limite = min(
        len(linhas),
        30
    )

    for indice in range(limite):

        linha = linhas[indice]

        pontuacao, mapeamento = _pontuar_cabecalho(
            linha
        )

        if pontuacao > melhor["pontuacao"]:

            melhor = {
                "pontuacao": pontuacao,
                "linha_cabecalho": indice,
                "mapeamento": mapeamento
            }

    linha_cabecalho = melhor["linha_cabecalho"]

    cabecalho = (
        linhas[linha_cabecalho]
        if linhas
        else []
    )

    colunas = []

    for indice, nome in enumerate(cabecalho):

        colunas.append({
            "indice": indice,
            "nome": (
                str(nome).strip()
                if nome is not None
                else f"Coluna {indice + 1}"
            )
        })

    previa = []

    inicio = linha_cabecalho + 1
    fim = inicio + 5

    for linha in linhas[inicio:fim]:

        previa.append([
            _valor_para_json(valor)
            for valor in linha
        ])

    return {
        "indice": indice_aba,
        "nome": aba["nome"],
        "linha_cabecalho": linha_cabecalho + 1,
        "pontuacao": melhor["pontuacao"],
        "colunas": colunas,
        "mapeamento": melhor["mapeamento"],
        "previa": previa
    }


def analisar_arquivo(conteudo, nome_arquivo):
    """
    Analisa o arquivo e retorna:

        - Abas disponíveis.
        - Aba sugerida.
        - Cabeçalhos encontrados.
        - Mapeamento sugerido.
        - Prévia dos registros.
    """

    abas_lidas = _carregar_arquivo(
        conteudo,
        nome_arquivo
    )

    if not abas_lidas:

        raise ValueError(
            "Nenhuma aba ou conteúdo foi encontrado."
        )

    abas_analisadas = []

    for indice, aba in enumerate(abas_lidas):

        resultado = _analisar_aba(
            aba,
            indice
        )

        abas_analisadas.append(resultado)

    abas_analisadas.sort(
        key=lambda aba: aba["pontuacao"],
        reverse=True
    )

    melhor_aba = abas_analisadas[0]

    return {
        "abas": abas_analisadas,
        "aba_sugerida": melhor_aba["indice"],
        "mapeamento_sugerido": melhor_aba["mapeamento"],
        "total_abas": len(abas_analisadas)
    }


# ============================================================
# CONVERSÃO DE VALORES MONETÁRIOS
# ============================================================

def converter_valor(texto):
    """
    Converte valores monetários para float.

    Exemplos:
        R$ 1.243,92 -> 1243.92
        +R$ 100,00  -> 100.00
        -R$ 50,00   -> -50.00
        1,234.56    -> 1234.56
    """

    if texto is None or texto == "":
        return 0.0

    if isinstance(texto, (int, float)):

        return float(texto)

    valor_original = str(texto).strip()

    if not valor_original:
        return 0.0

    negativo = (
        valor_original.startswith("-")
        or valor_original.startswith("−")
        or (
            valor_original.startswith("(")
            and valor_original.endswith(")")
        )
    )

    texto_limpo = (
        valor_original
        .replace("R$", "")
        .replace("BRL", "")
        .replace("+", "")
        .replace("−", "")
        .replace("-", "")
        .replace("(", "")
        .replace(")", "")
        .replace(" ", "")
    )

    if "," in texto_limpo:

        texto_limpo = (
            texto_limpo
            .replace(".", "")
            .replace(",", ".")
        )

    valor = float(texto_limpo)

    return -valor if negativo else valor


# ============================================================
# CONVERSÃO DE DATAS
# ============================================================

def _converter_data(valor):
    """
    Converte datas de diferentes formatos para datetime.date.
    """

    if isinstance(valor, datetime):
        return valor.date()

    if isinstance(valor, date):
        return valor

    if isinstance(valor, (int, float)):

        try:

            return (
                datetime(1899, 12, 30).date()
                + timedelta(days=int(valor))
            )

        except Exception:
            pass

    texto = str(valor).strip()

    formatos = [
        "%d/%m/%Y",
        "%d/%m/%y",
        "%Y-%m-%d",
        "%Y/%m/%d",
        "%d-%m-%Y",
        "%d.%m.%Y",
    ]

    for formato in formatos:

        try:

            return datetime.strptime(
                texto,
                formato
            ).date()

        except ValueError:
            continue

    raise ValueError(
        f"Data inválida: {texto}"
    )


# ============================================================
# CONVERSÃO DE HORAS
# ============================================================

def _converter_hora(valor):
    """
    Converte horários para datetime.time.
    """

    if isinstance(valor, datetime):
        return valor.time()

    if isinstance(valor, time):
        return valor

    if isinstance(valor, (int, float)):

        segundos = int(
            round(float(valor) * 86400)
        )

        segundos %= 86400

        return (
            datetime.min
            + timedelta(seconds=segundos)
        ).time()

    texto = str(valor).strip()

    if not texto:
        return time(0, 0)

    formatos = [
        "%H:%M:%S",
        "%H:%M"
    ]

    for formato in formatos:

        try:

            return datetime.strptime(
                texto,
                formato
            ).time()

        except ValueError:
            continue

    raise ValueError(
        f"Horário inválido: {texto}"
    )


# ============================================================
# ACESSO AOS VALORES DAS COLUNAS
# ============================================================

def _obter_celula(linha, indice):
    """
    Retorna o valor de uma coluna.

    Quando o campo não foi selecionado, retorna vazio.
    """

    if indice is None:
        return ""

    indice = int(indice)

    if indice < 0 or indice >= len(linha):
        return ""

    return linha[indice]


# ============================================================
# CLASSIFICAÇÃO DE RECEBIMENTOS E PAGAMENTOS
# ============================================================

def _classificar_movimentacao(
    valor,
    tipo,
    valor_original=None
):
    """
    Determina se uma movimentação é recebimento ou pagamento.

    Prioridade:
        1. Descrição explícita da movimentação.
        2. Sinal positivo ou negativo do valor.
        3. Se não houver informação suficiente, gera erro.

    Não presume que todo valor positivo seja recebimento
    quando o arquivo não apresenta essa informação.
    """

    descricao = normalizar_texto(tipo)

    termos_recebimento = (
        "recebido",
        "credito",
        "entrada",
        "deposito",
        "transferencia recebida",
        "pix recebido"
    )

    termos_pagamento = (
        "enviado",
        "debito",
        "saida",
        "pagamento",
        "compra",
        "saque",
        "pix enviado"
    )

    indica_recebimento = any(
        termo in descricao
        for termo in termos_recebimento
    )

    indica_pagamento = any(
        termo in descricao
        for termo in termos_pagamento
    )

    if indica_recebimento and indica_pagamento:

        raise ValueError(
            "A descrição apresenta indicações conflitantes."
        )

    if indica_recebimento:
        return abs(valor), None

    if indica_pagamento:
        return None, abs(valor)

    texto = str(
        valor_original or ""
    ).strip()

    possui_sinal = (
        texto.startswith("+")
        or texto.startswith("-")
        or texto.startswith("−")
    )

    if possui_sinal:

        if valor > 0:
            return valor, None

        if valor < 0:
            return None, abs(valor)

    raise ValueError(
        "Não foi possível determinar se o valor representa "
        "um recebimento ou pagamento. Verifique a descrição "
        "ou utilize colunas separadas."
    )


# ============================================================
# LEITURA COM MAPEAMENTO CONFIRMADO
# ============================================================

def ler_arquivo_mapeado(
    conteudo,
    nome_arquivo,
    mapeamento
):
    """
    Processa o arquivo utilizando as escolhas confirmadas
    pelo usuário na interface.

    O mapeamento utiliza índices de colunas começando em zero.

    Exemplo:

        {
            "aba": 0,
            "linha_cabecalho": 1,
            "data": 0,
            "hora": 1,
            "tipo": 2,
            "nome": 3,
            "forma": 4,
            "valor": 5
        }

    Para valores separados:

        {
            "aba": 0,
            "linha_cabecalho": 1,
            "data": 0,
            "tipo": 1,
            "nome": 2,
            "recebido": 3,
            "pago": 4
        }
    """

    abas = _carregar_arquivo(
        conteudo,
        nome_arquivo
    )

    indice_aba = int(
        mapeamento.get("aba", 0)
    )

    if indice_aba < 0 or indice_aba >= len(abas):

        raise ValueError(
            "A aba selecionada não existe no arquivo."
        )

    aba = abas[indice_aba]

    linhas = aba["linhas"]

    linha_cabecalho = int(
        mapeamento.get("linha_cabecalho", 1)
    )

    if (
        linha_cabecalho < 1
        or linha_cabecalho > len(linhas)
    ):

        raise ValueError(
            "A linha de cabeçalho selecionada é inválida."
        )

    dados = linhas[linha_cabecalho:]

    indice_data = mapeamento.get("data")
    indice_hora = mapeamento.get("hora")
    indice_tipo = mapeamento.get("tipo")
    indice_nome = mapeamento.get("nome")
    indice_forma = mapeamento.get("forma")

    indice_valor = mapeamento.get("valor")
    indice_recebido = mapeamento.get("recebido")
    indice_pago = mapeamento.get("pago")

    if indice_data is None:

        raise ValueError(
            "Selecione a coluna que contém as datas."
        )

    usa_valor_unico = indice_valor is not None

    usa_valores_separados = (
        indice_recebido is not None
        or indice_pago is not None
    )

    if usa_valor_unico == usa_valores_separados:

        raise ValueError(
            "Selecione uma coluna de valor único ou "
            "as colunas separadas de recebimentos e pagamentos."
        )

    registros = []
    ignoradas = []

    for numero, linha in enumerate(
        dados,
        start=linha_cabecalho + 1
    ):

        if not linha:
            continue

        if all(
            valor is None or str(valor).strip() == ""
            for valor in linha
        ):
            continue

        try:

            data = _converter_data(
                _obter_celula(
                    linha,
                    indice_data
                )
            )

            hora = _converter_hora(
                _obter_celula(
                    linha,
                    indice_hora
                )
            )

            tipo = str(
                _obter_celula(
                    linha,
                    indice_tipo
                ) or ""
            ).strip()

            nome = str(
                _obter_celula(
                    linha,
                    indice_nome
                ) or ""
            ).strip()

            forma = str(
                _obter_celula(
                    linha,
                    indice_forma
                ) or ""
            ).strip()

            # ----------------------------------------------
            # MODELO COM UMA COLUNA DE VALOR
            # ----------------------------------------------

            if usa_valor_unico:

                valor_bruto = _obter_celula(
                    linha,
                    indice_valor
                )

                if (
                    valor_bruto is None
                    or str(valor_bruto).strip() == ""
                ):
                    continue

                valor = converter_valor(
                    valor_bruto
                )

                recebido, pago = _classificar_movimentacao(
                    valor,
                    tipo,
                    valor_bruto
                )

            # ----------------------------------------------
            # MODELO COM COLUNAS SEPARADAS
            # ----------------------------------------------

            else:

                valor_recebido = _obter_celula(
                    linha,
                    indice_recebido
                )

                valor_pago = _obter_celula(
                    linha,
                    indice_pago
                )

                recebido = (
                    converter_valor(valor_recebido)
                    if valor_recebido not in (None, "")
                    else None
                )

                pago = (
                    converter_valor(valor_pago)
                    if valor_pago not in (None, "")
                    else None
                )

                if recebido is not None and recebido < 0:

                    raise ValueError(
                        "Valor negativo encontrado na coluna "
                        "de recebimentos."
                    )

                if pago is not None and pago < 0:

                    raise ValueError(
                        "Valor negativo encontrado na coluna "
                        "de pagamentos."
                    )

                if (
                    recebido is not None
                    and recebido > 0
                    and pago is not None
                    and pago > 0
                ):

                    raise ValueError(
                        "A mesma linha contém recebimento "
                        "e pagamento. Verifique o mapeamento."
                    )

            if recebido is None and pago is None:
                continue

            if not forma and tipo.lower().startswith("pix"):
                forma = "Pix"

            registros.append({
                "data": data,
                "hora": hora,
                "tipo": tipo,
                "nome": nome,
                "forma": forma,
                "recebido": recebido,
                "pago": pago,
            })

        except Exception as erro:

            ignoradas.append({
                "linha": numero,
                "motivo": str(erro)
            })

    if not registros:

        motivos = "; ".join(
            item["motivo"]
            for item in ignoradas[:3]
        )

        raise ValueError(
            "Nenhuma movimentação válida foi encontrada. "
            "Verifique o mapeamento. "
            f"{motivos}"
        )

    registros.sort(
        key=lambda registro: (
            registro["data"],
            registro["hora"]
        )
    )

    return registros, ignoradas


# ============================================================
# LEITURA DO CSV ANTIGO
# ============================================================

def ler_extrato(caminho):
    """
    Mantém a compatibilidade com o formato CSV antigo
    utilizado pela aplicação.
    """

    caminho = Path(caminho)

    conteudo = caminho.read_bytes()

    texto = _decodificar_csv(conteudo)

    linhas = [
        linha
        for linha in texto.splitlines()
        if linha.strip()
    ]

    registros = []
    ignoradas = []

    for numero, linha in enumerate(
        linhas[1:],
        start=2
    ):

        try:

            campos = _quebrar_linha(linha)

            data_txt, hora_txt, tipo, nome, valor_txt = campos[:5]

            forma = (
                campos[5].strip()
                if len(campos) > 5
                else ""
            )

            data = datetime.strptime(
                data_txt.strip(),
                "%Y-%m-%d"
            ).date()

            hora = datetime.strptime(
                hora_txt.strip(),
                "%H:%M"
            ).time()

            valor = converter_valor(
                valor_txt
            )

        except Exception:

            ignoradas.append(numero)
            continue

        if not forma and tipo.lower().startswith("pix"):
            forma = "Pix"

        registros.append({
            "data": data,
            "hora": hora,
            "tipo": tipo.strip(),
            "nome": nome.strip(),
            "forma": forma,
            "recebido": valor if valor > 0 else None,
            "pago": -valor if valor < 0 else None,
        })

    registros.sort(
        key=lambda registro: (
            registro["data"],
            registro["hora"]
        )
    )

    return registros, ignoradas


# ============================================================
# FORMATAÇÃO DO CABEÇALHO DO EXCEL
# ============================================================

def _estilizar_cabecalho(
    ws,
    linha,
    colunas
):

    for col in range(1, colunas + 1):

        celula = ws.cell(
            row=linha,
            column=col
        )

        celula.font = Font(
            name=FONTE,
            bold=True,
            color="FFFFFF"
        )

        celula.fill = PatternFill(
            "solid",
            fgColor="1F3864"
        )

        celula.alignment = Alignment(
            horizontal="center",
            vertical="center"
        )


# ============================================================
# ABA DE MOVIMENTAÇÕES
# ============================================================

def _escrever_aba_movimentos(
    ws,
    registros,
    titulo_total
):

    ws.append(CABECALHO)

    _estilizar_cabecalho(
        ws,
        1,
        len(CABECALHO)
    )

    for registro in registros:

        ws.append([
            registro["data"],
            registro["hora"],
            registro["tipo"],
            registro["nome"],
            registro["forma"],
            registro["recebido"],
            registro["pago"],
        ])

    ultima = ws.max_row

    for linha in ws.iter_rows(
        min_row=2,
        max_row=ultima
    ):

        linha[0].number_format = FORMATO_DATA
        linha[1].number_format = FORMATO_HORA
        linha[5].number_format = FORMATO_MOEDA
        linha[6].number_format = FORMATO_MOEDA

        for celula in linha:

            celula.font = Font(
                name=FONTE
            )

    # Linha de total.
    linha_total = ultima + 2

    ws.cell(
        row=linha_total,
        column=4,
        value=titulo_total
    )

    ws.cell(
        row=linha_total,
        column=6,
        value=f"=SUBTOTAL(109,F2:F{ultima})"
    )

    ws.cell(
        row=linha_total,
        column=7,
        value=f"=SUBTOTAL(109,G2:G{ultima})"
    )

    for col in (4, 6, 7):

        celula = ws.cell(
            row=linha_total,
            column=col
        )

        celula.font = Font(
            name=FONTE,
            bold=True
        )

        if col in (6, 7):

            celula.number_format = FORMATO_MOEDA

    ws.auto_filter.ref = f"A1:G{ultima}"

    ws.freeze_panes = "A2"

    larguras = [
        12,
        8,
        22,
        42,
        20,
        16,
        16
    ]

    for indice, largura in enumerate(
        larguras,
        start=1
    ):

        ws.column_dimensions[
            get_column_letter(indice)
        ].width = largura

    return ultima


# ============================================================
# ABA RESUMO
# ============================================================

def _escrever_resumo(
    ws,
    registros,
    ultima_extrato
):

    ws.append([
        "Mês",
        "Fim do mês",
        "Qtd. recebimentos",
        "Valor recebido",
        "Valor pago",
        "Saldo do mês"
    ])

    _estilizar_cabecalho(
        ws,
        1,
        6
    )

    meses = sorted({
        (
            registro["data"].year,
            registro["data"].month
        )
        for registro in registros
    })

    aba = "'Extrato completo'"

    intervalo_data = (
        f"{aba}!$A$2:$A${ultima_extrato}"
    )

    intervalo_rec = (
        f"{aba}!$F$2:$F${ultima_extrato}"
    )

    intervalo_pago = (
        f"{aba}!$G$2:$G${ultima_extrato}"
    )

    for indice, (ano, mes) in enumerate(
        meses,
        start=2
    ):

        ws.cell(
            row=indice,
            column=1,
            value=date(ano, mes, 1)
        ).number_format = "mm/yyyy"

        ws.cell(
            row=indice,
            column=2,
            value=f"=EDATE(A{indice},1)"
        ).number_format = FORMATO_DATA

        ws.cell(
            row=indice,
            column=3,
            value=(
                f'=COUNTIFS({intervalo_data},">="&A{indice},'
                f'{intervalo_data},"<"&B{indice},'
                f'{intervalo_rec},">0")'
            )
        )

        ws.cell(
            row=indice,
            column=4,
            value=(
                f'=SUMIFS({intervalo_rec},'
                f'{intervalo_data},">="&A{indice},'
                f'{intervalo_data},"<"&B{indice})'
            )
        ).number_format = FORMATO_MOEDA

        ws.cell(
            row=indice,
            column=5,
            value=(
                f'=SUMIFS({intervalo_pago},'
                f'{intervalo_data},">="&A{indice},'
                f'{intervalo_data},"<"&B{indice})'
            )
        ).number_format = FORMATO_MOEDA

        ws.cell(
            row=indice,
            column=6,
            value=f"=D{indice}-E{indice}"
        ).number_format = FORMATO_MOEDA

        for col in range(1, 7):

            ws.cell(
                row=indice,
                column=col
            ).font = Font(
                name=FONTE
            )

    ultima = 1 + len(meses)

    total = ultima + 1

    ws.cell(
        row=total,
        column=1,
        value="TOTAL"
    )

    ws.cell(
        row=total,
        column=3,
        value=f"=SUM(C2:C{ultima})"
    )

    ws.cell(
        row=total,
        column=4,
        value=f"=SUM(D2:D{ultima})"
    ).number_format = FORMATO_MOEDA

    ws.cell(
        row=total,
        column=5,
        value=f"=SUM(E2:E{ultima})"
    ).number_format = FORMATO_MOEDA

    ws.cell(
        row=total,
        column=6,
        value=f"=D{total}-E{total}"
    ).number_format = FORMATO_MOEDA

    for col in range(1, 7):

        ws.cell(
            row=total,
            column=col
        ).font = Font(
            name=FONTE,
            bold=True
        )

    nota = total + 2

    ws.cell(
        row=nota,
        column=1,
        value=(
            "Valor recebido = entradas e devoluções recebidas. "
            "Valor pago = saídas, pagamentos e devoluções feitas."
        )
    ).font = Font(
        name=FONTE,
        italic=True
    )

    larguras = [
        12,
        14,
        20,
        18,
        18,
        18
    ]

    for indice, largura in enumerate(
        larguras,
        start=1
    ):

        ws.column_dimensions[
            get_column_letter(indice)
        ].width = largura

    ws.freeze_panes = "A2"


# ============================================================
# CORREÇÃO DOS FORMATOS DA PLANILHA
# ============================================================

def forcar_formatos(caminho):
    """
    Garante a aplicação dos formatos de data, hora e moeda.
    """

    caminho = Path(caminho)

    temporario = caminho.with_suffix(".tmp")

    with zipfile.ZipFile(caminho) as origem:

        with zipfile.ZipFile(
            temporario,
            "w",
            zipfile.ZIP_DEFLATED
        ) as destino:

            for item in origem.infolist():

                dados = origem.read(
                    item.filename
                )

                if item.filename == "xl/styles.xml":

                    xml = dados.decode("utf-8")

                    xml = re.sub(
                        r'<xf numFmtId="(\d+)" fontId="(\d+)"',
                        r'<xf numFmtId="\1" fontId="\2" '
                        r'applyNumberFormat="1" applyFont="1"',
                        xml
                    )

                    dados = xml.encode("utf-8")

                destino.writestr(
                    item,
                    dados
                )

    shutil.move(
        str(temporario),
        str(caminho)
    )


# ============================================================
# GERAÇÃO DA PLANILHA FINAL
# ============================================================

def gerar_planilha(
    registros,
    saida
):
    """
    Gera a planilha final com três abas:

        1. Recebidos.
        2. Extrato completo.
        3. Resumo.
    """

    wb = Workbook()

    # ----------------------------------------------
    # ABA RECEBIDOS
    # ----------------------------------------------

    ws_rec = wb.active

    ws_rec.title = "Recebidos"

    somente_recebidos = [
        registro
        for registro in registros
        if registro["recebido"] is not None
    ]

    _escrever_aba_movimentos(
        ws_rec,
        somente_recebidos,
        "TOTAL RECEBIDO"
    )

    # ----------------------------------------------
    # ABA EXTRATO COMPLETO
    # ----------------------------------------------

    ws_all = wb.create_sheet(
        "Extrato completo"
    )

    ultima = _escrever_aba_movimentos(
        ws_all,
        registros,
        "TOTAL GERAL"
    )

    # ----------------------------------------------
    # ABA RESUMO
    # ----------------------------------------------

    ws_res = wb.create_sheet(
        "Resumo"
    )

    _escrever_resumo(
        ws_res,
        registros,
        ultima
    )

    # Salva o arquivo.
    wb.save(saida)

    # Corrige a aplicação dos formatos.
    forcar_formatos(saida)

    return (
        len(somente_recebidos),
        len(registros)
    )


# ============================================================
# LOCALIZAÇÃO DO CSV PARA EXECUÇÃO MANUAL
# ============================================================

def localizar_csv():
    """
    Procura o CSV do extrato nas pastas conhecidas.
    """

    for pasta in PASTAS_BUSCA:

        preferido = pasta / "extrato.csv"

        if preferido.exists():
            return preferido

    for pasta in PASTAS_BUSCA:

        if pasta.exists():

            candidatos = sorted(
                pasta.glob("*.csv")
            )

            if candidatos:
                return candidatos[0]

    return None


# ============================================================
# FORMATAÇÃO DE MOEDA
# ============================================================

def brl(valor):
    """
    Formata números no padrão brasileiro.

    Exemplo:
        1234.56 -> R$ 1.234,56
    """

    texto = f"{valor:,.2f}"

    texto = texto.replace(",", "X")
    texto = texto.replace(".", ",")
    texto = texto.replace("X", ".")

    return f"R$ {texto}"


# ============================================================
# EXECUÇÃO PELO TERMINAL
# ============================================================

def main():

    if len(sys.argv) > 1:

        entrada = Path(
            sys.argv[1]
        )

    else:

        entrada = localizar_csv()

    saida = (
        Path(sys.argv[2])
        if len(sys.argv) > 2
        else ARQUIVO_SAIDA
    )

    if entrada is None or not entrada.exists():

        print("CSV do extrato não encontrado.")

        print("Procurei em:")

        for pasta in PASTAS_BUSCA:

            print(f"  - {pasta}")

        sys.exit(1)

    print(
        f"Lendo o extrato     : {entrada}"
    )

    registros, ignoradas = ler_extrato(
        entrada
    )

    qtd_rec, qtd_total = gerar_planilha(
        registros,
        saida
    )

    total_rec = sum(
        registro["recebido"] or 0
        for registro in registros
    )

    total_pago = sum(
        registro["pago"] or 0
        for registro in registros
    )

    print(
        f"Movimentações lidas : {qtd_total}"
    )

    print(
        f"Recebimentos        : {qtd_rec}"
    )

    print(
        f"Total recebido      : {brl(total_rec)}"
    )

    print(
        f"Total pago          : {brl(total_pago)}"
    )

    if ignoradas:

        print(
            "Linhas ignoradas (formato inesperado): "
            f"{ignoradas}"
        )

    print(
        f"Planilha gerada em  : {saida}"
    )


if __name__ == "__main__":
    main()
