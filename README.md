# Organizador de Extratos Bancários

Aplicação web desenvolvida em Python para importar, organizar e analisar extratos bancários de forma automatizada.

O sistema permite importar arquivos de diferentes formatos, identificar suas colunas, revisar o mapeamento dos dados e gerar uma planilha Excel organizada com informações financeiras.

## Objetivo

Facilitar a organização e a visualização de movimentações bancárias por meio de uma aplicação web que automatiza a leitura de extratos e a geração de relatórios em Excel.

## Funcionalidades

- Importação de arquivos CSV, XLSX e XLS.
- Identificação automática de colunas e cabeçalhos.
- Seleção manual de abas e mapeamento de colunas.
- Pré-visualização dos dados antes do processamento.
- Classificação de recebimentos e pagamentos.
- Cálculo de totais e saldo.
- Geração de planilhas Excel organizadas.
- Histórico de arquivos processados.
- Download dos arquivos originais e processados.
- Interface com tema claro e escuro.

## Tecnologias utilizadas

- Python
- FastAPI
- HTML5
- CSS3
- JavaScript
- SQLite
- OpenPyXL
- xlrd
- Jinja2

## Estrutura do projeto

```text
extrato/
├── app/
│   ├── main.py
│   ├── services/
│   │   └── processador.py
│   ├── static/
│   │   ├── css/
│   │   └── js/
│   └── templates/
│       └── index.html
├── organizar_extrato.py
├── requirements.txt
├── .gitignore
└── README.md
```

## Instalação e execução

### 1. Clonar o repositório

```bash
git clone URL_DO_REPOSITORIO
```

### 2. Acessar a pasta

```bash
cd extrato
```

### 3. Criar um ambiente virtual

```bash
python -m venv .venv
```

### 4. Ativar o ambiente virtual

Windows PowerShell:

```powershell
.venv\Scripts\Activate.ps1
```

### 5. Instalar as dependências

```bash
pip install -r requirements.txt
```

### 6. Executar a aplicação

```bash
uvicorn app.main:app --reload
```

### 7. Acessar no navegador

```text
http://127.0.0.1:8000
```

## Observações

- Os arquivos importados e as planilhas geradas são armazenados localmente.
- Os dados financeiros e o banco de dados local não fazem parte do repositório.
- Utilize arquivos de teste sem informações bancárias reais ao experimentar a aplicação.

## Autora

Nycolle Jenifer

Desenvolvimento backend com Python.