// =====================================================
// CONFIGURAÇÃO DA API
// =====================================================

const API_URL = window.API_URL || "";

function apiUrl(endpoint) {
    return `${API_URL}${endpoint}`;
}

// =====================================================
// ELEMENTOS DA AUTENTICAÇÃO
// =====================================================

const loginScreen = document.getElementById("login-screen");
const appContainer = document.getElementById("app-container");

const loginForm = document.getElementById("login-form");
const loginEmail = document.getElementById("login-email");
const loginSenha = document.getElementById("login-senha");

const loginMensagem = document.getElementById("login-mensagem");
const loginButton = document.getElementById("login-button");

const logoutButton = document.getElementById("logout-button");


const usuarioNome = document.getElementById("usuario-nome");
const usuarioEmail = document.getElementById("usuario-email");
const usuarioPerfil = document.getElementById("usuario-perfil");

// =====================================================
// ELEMENTOS DO DOM
// =====================================================

const arquivoInput = document.getElementById("arquivo");
const botaoProcessar = document.getElementById("processar");
const botaoRemover = document.getElementById("remover-arquivo");

const areaUpload = document.getElementById("drop-area");
const arquivoSelecionado = document.getElementById("arquivo-selecionado");
const nomeArquivo = document.getElementById("nome-arquivo");

const mensagem = document.getElementById("mensagem");

const mapeamentoContainer = document.getElementById("mapeamento-container");
const botaoConfirmarMapeamento = document.getElementById("confirmar-mapeamento");
const botaoCancelarMapeamento = document.getElementById("cancelar-mapeamento");

const campoAba = document.getElementById("mapping-aba");
const campoCabecalho = document.getElementById("mapping-cabecalho");

const campoData = document.getElementById("mapping-data");
const campoHora = document.getElementById("mapping-hora");
const campoTipo = document.getElementById("mapping-tipo");
const campoNome = document.getElementById("mapping-nome");
const campoForma = document.getElementById("mapping-forma");

const campoValor = document.getElementById("mapping-valor");
const campoRecebido = document.getElementById("mapping-recebido");
const campoPago = document.getElementById("mapping-pago");

const modoValorUnico = document.getElementById("modo-valor-unico");
const modoValorSeparado = document.getElementById("modo-valor-separado");

const containerValorUnico = document.getElementById(
    "mapping-valor-unico-container"
);

const containerValoresSeparados = document.getElementById(
    "mapping-valores-separados-container"
);

const nomeArquivoMapeamento = document.getElementById(
    "mapping-nome-arquivo"
);

const previewCabecalho = document.getElementById(
    "mapping-preview-head"
);

const previewCorpo = document.getElementById(
    "mapping-preview-body"
);

const campoFiltroCompleto = document.getElementById("filtro-completo");
const tabelaCompleta = document.getElementById("tabela-completa");
const paginacaoCompleta = document.getElementById("paginacao-completa");
const contadorCompleto = document.getElementById("contador-completo");

const tabelaRecebidos = document.getElementById("tabela-recebidos");
const contadorRecebidos = document.getElementById("contador-recebidos");
const paginacaoRecebidos = document.getElementById("paginacao-recebidos");

const resumoTotalRecebido = document.getElementById("resumo-total-recebido");
const resumoTotalPago = document.getElementById("resumo-total-pago");
const resumoSaldo = document.getElementById("resumo-saldo");
const resumoMovimentacoes = document.getElementById("resumo-movimentacoes");

const resumoQuantidadeRecebimentos = document.getElementById(
    "resumo-quantidade-recebimentos"
);

const tabelaResumoMensal = document.getElementById("tabela-resumo-mensal");

const listaExtratos = document.getElementById("lista-extratos");
const contadorExtratos = document.getElementById("contador-extratos");

const tituloExtratoSelecionado = document.getElementById(
    "titulo-extrato-selecionado"
);

const descricaoExtratoSelecionado = document.getElementById(
    "descricao-extrato-selecionado"
);


// =====================================================
// VARIÁVEIS DE CONTROLE
// =====================================================

let tokenCSRF = null;

let usuarioAtual = null;

let arquivoAtual = null;

let analiseAtual = null;

let movimentacoesCompletas = [];
let movimentacoesFiltradas = [];
let movimentacoesRecebidas = [];

let paginaAtual = 1;
let paginaRecebidosAtual = 1;

let extratoSelecionado = null;

let processamentoEmAndamento = false;

const ITENS_POR_PAGINA = 50;

const FORMATOS_PERMITIDOS = ["csv", "xlsx", "xls"];



// =====================================================
// AUTENTICAÇÃO E CONTROLE DE SESSÃO
// =====================================================

async function apiFetch(endpoint, options = {}) {

    const cabecalhos = new Headers(options.headers || {});

    const metodo = (options.method || "GET").toUpperCase();

    const metodosProtegidos = [
        "POST",
        "PUT",
        "PATCH",
        "DELETE"
    ];

    if (
        metodosProtegidos.includes(metodo) &&
        tokenCSRF
    ) {

        cabecalhos.set(
            "X-CSRF-Token",
            tokenCSRF
        );

    }

    const resposta = await fetch(apiUrl(endpoint), {
        ...options,
        headers: cabecalhos,
        credentials: "include"
    });

    if (resposta.status === 401) {

        mostrarLogin(
            "Sua sessão expirou. Entre novamente."
        );

    }

    return resposta;

}


function exibirMensagemLogin(texto, tipo = "error") {

    loginMensagem.textContent = texto;

    loginMensagem.className =
        `login-message ${tipo}`;

}


function limparMensagemLogin() {

    loginMensagem.textContent = "";

    loginMensagem.className =
        "login-message hidden";

}


function mostrarLogin(mensagemInicial = "") {

    tokenCSRF = null;
    usuarioAtual = null;

    appContainer.classList.add("hidden");

    loginScreen.classList.remove("hidden");

    loginSenha.value = "";

    if (mensagemInicial) {

        exibirMensagemLogin(
            mensagemInicial,
            "error"
        );

    } else {

        limparMensagemLogin();

    }

}


function mostrarAplicacao(usuario) {

    usuarioAtual = usuario;

    usuarioNome.textContent =
        usuario.nome || "Usuário";

    usuarioEmail.textContent =
        usuario.email || "";

    usuarioPerfil.textContent =
        usuario.perfil === "admin"
            ? "Administrador"
            : "Usuário";

    loginScreen.classList.add("hidden");

    appContainer.classList.remove("hidden");

}


async function verificarSessao() {

    try {

        const resposta = await fetch(
            apiUrl("/api/auth/me"),
            {
                method: "GET",
                credentials: "include"
            }
        );

        if (!resposta.ok) {

            mostrarLogin();

            return false;

        }

        const dados = await resposta.json();

        if (
            !dados.autenticado ||
            !dados.usuario ||
            !dados.csrf_token
        ) {

            mostrarLogin();

            return false;

        }

        tokenCSRF = dados.csrf_token;

        mostrarAplicacao(dados.usuario);

        await carregarHistorico();

        return true;

    } catch (erro) {

        console.error(
            "Erro ao verificar sessão:",
            erro
        );

        mostrarLogin(
            "Não foi possível conectar ao servidor. Verifique se o backend está iniciado."
        );

        return false;

    }

}


async function realizarLogin(evento) {

    evento.preventDefault();

    const email = loginEmail.value.trim();

    const senha = loginSenha.value;

    if (!email || !senha) {

        exibirMensagemLogin(
            "Informe seu e-mail e sua senha."
        );

        return;

    }

    loginButton.disabled = true;

    loginButton.textContent = "Entrando...";

    limparMensagemLogin();

    try {

        const resposta = await fetch(
            apiUrl("/api/auth/login"),
            {
                method: "POST",

                credentials: "include",

                headers: {
                    "Content-Type": "application/json"
                },

                body: JSON.stringify({
                    email,
                    senha
                })
            }
        );

        const dados = await resposta.json();

        if (!resposta.ok) {

            throw new Error(
                dados.detail ||
                "Não foi possível realizar o login."
            );

        }

        loginSenha.value = "";

        const autenticado = await verificarSessao();

        if (!autenticado) {

            throw new Error(
                "Login realizado, mas não foi possível validar a sessão."
            );

        }

    } catch (erro) {

        console.error(
            "Erro no login:",
            erro
        );

        exibirMensagemLogin(
            erro.message || "Erro ao realizar login."
        );

    } finally {

        loginButton.disabled = false;

        loginButton.textContent = "Entrar";

    }

}


async function realizarLogout() {

    logoutButton.disabled = true;

    try {

        const resposta = await apiFetch(
            "/api/auth/logout",
            {
                method: "POST"
            }
        );

        const dados = await resposta.json();

        if (!resposta.ok) {

            throw new Error(
                dados.detail ||
                "Não foi possível encerrar a sessão."
            );

        }

        mostrarLogin();

    } catch (erro) {

        console.error(
            "Erro ao encerrar sessão:",
            erro
        );

        alert(
            erro.message ||
            "Erro ao encerrar a sessão."
        );

    } finally {

        logoutButton.disabled = false;

    }

}


// =====================================================
// FORMATAÇÕES
// =====================================================

function formatarMoeda(valor) {

    if (valor === null || valor === undefined || valor === "") {
        return "-";
    }

    const numero = Number(valor);

    if (!Number.isFinite(numero)) {
        return "-";
    }

    return new Intl.NumberFormat("pt-BR", {
        style: "currency",
        currency: "BRL"
    }).format(numero);

}


function formatarNumero(valor) {

    return new Intl.NumberFormat("pt-BR").format(
        Number(valor) || 0
    );

}


function formatarDataImportacao(data) {

    if (!data) {
        return "Data não informada";
    }

    const dataConvertida = new Date(data);

    if (Number.isNaN(dataConvertida.getTime())) {
        return data;
    }

    return dataConvertida.toLocaleString("pt-BR", {
        dateStyle: "short",
        timeStyle: "short"
    });

}


// Converte uma data no formato DD/MM/AAAA para um objeto Date.
function converterData(data) {

    if (!data) {
        return null;
    }

    const partes = String(data).split("/");

    if (partes.length !== 3) {
        return null;
    }

    const dia = Number(partes[0]);
    const mes = Number(partes[1]);
    const ano = Number(partes[2]);

    const dataConvertida = new Date(ano, mes - 1, dia);

    if (
        Number.isNaN(dataConvertida.getTime()) ||
        dataConvertida.getDate() !== dia ||
        dataConvertida.getMonth() !== mes - 1 ||
        dataConvertida.getFullYear() !== ano
    ) {
        return null;
    }

    return dataConvertida;

}


// =====================================================
// MENSAGENS
// =====================================================

function exibirMensagem(texto, tipo) {

    mensagem.textContent = texto;
    mensagem.className = `message ${tipo}`;

}


function ocultarMensagem() {

    mensagem.textContent = "";
    mensagem.className = "message hidden";

}


// =====================================================
// CONTROLE DA INTERFACE DE MAPEAMENTO
// =====================================================

function ocultarMapeamento() {

    mapeamentoContainer.classList.add("hidden");

    analiseAtual = null;

    previewCabecalho.innerHTML = "";
    previewCorpo.innerHTML = "";

}


function limparMapeamento() {

    ocultarMapeamento();

    campoAba.innerHTML = "";
    campoCabecalho.value = "1";

    [
        campoData,
        campoHora,
        campoTipo,
        campoNome,
        campoForma,
        campoValor,
        campoRecebido,
        campoPago
    ].forEach((campo) => {

        campo.innerHTML = "";

    });

    nomeArquivoMapeamento.textContent = "-";

    modoValorUnico.checked = true;

    atualizarModoValor();

}


function atualizarModoValor() {

    const modo = document.querySelector(
        'input[name="modo-valor"]:checked'
    )?.value;

    const valorUnico = modo === "unico";

    containerValorUnico.classList.toggle(
        "hidden",
        !valorUnico
    );

    containerValoresSeparados.classList.toggle(
        "hidden",
        valorUnico
    );

}





// =====================================================
// IMPORTAÇÃO DE ARQUIVOS
// =====================================================

function selecionarArquivo(arquivo) {

    if (!arquivo) {
        return;
    }

    if (processamentoEmAndamento) {
        return;
    }

    const extensao = arquivo.name
        .split(".")
        .pop()
        .toLowerCase();

    if (!FORMATOS_PERMITIDOS.includes(extensao)) {

        exibirMensagem(
            "Formato inválido. Selecione um arquivo CSV, XLSX ou XLS.",
            "error"
        );

        arquivoInput.value = "";

        return;
    }

    arquivoAtual = arquivo;

    limparMapeamento();

    nomeArquivo.textContent = arquivo.name;

    nomeArquivoMapeamento.textContent = arquivo.name;

    arquivoSelecionado.classList.remove("hidden");

    botaoProcessar.disabled = false;
    botaoProcessar.textContent = "Analisar extrato";

    ocultarMensagem();

}


arquivoInput.addEventListener("change", (evento) => {

    selecionarArquivo(evento.target.files[0]);

});


botaoRemover.addEventListener("click", () => {

    if (processamentoEmAndamento) {
        return;
    }

    arquivoAtual = null;

    arquivoInput.value = "";

    arquivoSelecionado.classList.add("hidden");

    botaoProcessar.disabled = true;
    botaoProcessar.textContent = "Analisar extrato";

    limparMapeamento();

    ocultarMensagem();

});


botaoCancelarMapeamento.addEventListener("click", () => {

    if (processamentoEmAndamento) {
        return;
    }

    limparMapeamento();

    botaoProcessar.disabled = !arquivoAtual;

    exibirMensagem(
        "Conferência do mapeamento cancelada.",
        "info"
    );

});


// =====================================================
// ARRASTAR E SOLTAR ARQUIVOS
// =====================================================

areaUpload.addEventListener("dragover", (evento) => {

    evento.preventDefault();

    areaUpload.classList.add("dragover");

});


areaUpload.addEventListener("dragleave", () => {

    areaUpload.classList.remove("dragover");

});


areaUpload.addEventListener("drop", (evento) => {

    evento.preventDefault();

    areaUpload.classList.remove("dragover");

    selecionarArquivo(evento.dataTransfer.files[0]);

});


// =====================================================
// ANALISAR ARQUIVO
// =====================================================

botaoProcessar.addEventListener("click", async () => {

    if (!arquivoAtual) {

        exibirMensagem(
            "Selecione um arquivo antes de continuar.",
            "error"
        );

        return;

    }

    await analisarArquivo();

});


async function analisarArquivo() {

    const formulario = new FormData();

    formulario.append("arquivo", arquivoAtual);

    botaoProcessar.disabled = true;
    botaoProcessar.textContent = "Analisando...";

    ocultarMensagem();

    try {

        const resposta = await apiFetch("/api/analisar", {
            method: "POST",
            body: formulario
        });

        const dados = await resposta.json();

        if (!resposta.ok) {

            throw new Error(
                dados.detail || "Não foi possível analisar o arquivo."
            );

        }

        if (!dados.sucesso || !dados.analise) {

            throw new Error(
                "A análise do arquivo não retornou os dados esperados."
            );

        }

        analiseAtual = dados.analise;

        preencherMapeamento(analiseAtual);

        mapeamentoContainer.classList.remove("hidden");

        botaoProcessar.disabled = true;

        exibirMensagem(
            dados.mensagem ||
            "Arquivo analisado. Confira o mapeamento das colunas.",
            "success"
        );

    } catch (erro) {

        exibirMensagem(
            erro.message || "Erro ao analisar o arquivo.",
            "error"
        );

        botaoProcessar.disabled = !arquivoAtual;

    } finally {

        botaoProcessar.textContent = "Analisar extrato";

    }

}


// =====================================================
// LOCALIZAR A PLANILHA SELECIONADA
// =====================================================

function obterAbaSelecionada() {

    if (!analiseAtual || !Array.isArray(analiseAtual.abas)) {
        return null;
    }

    const indiceSelecionado = Number(campoAba.value);

    return analiseAtual.abas.find((aba) => {

        return Number(aba.indice) === indiceSelecionado;

    }) || null;

}


// =====================================================
// PREENCHER MAPEAMENTO
// =====================================================

function preencherMapeamento(analise) {

    if (
        !analise ||
        !Array.isArray(analise.abas) ||
        analise.abas.length === 0
    ) {

        throw new Error(
            "A análise não retornou nenhuma planilha válida."
        );

    }

    nomeArquivoMapeamento.textContent =
        arquivoAtual?.name || "-";

    preencherAbas(analise);

    const abaSelecionada = obterAbaSelecionada();

    if (!abaSelecionada) {

        throw new Error(
            "Não foi possível identificar a planilha selecionada."
        );

    }

    atualizarCamposDaAba(abaSelecionada);

}


// =====================================================
// PLANILHAS DISPONÍVEIS
// =====================================================

function preencherAbas(analise) {

    campoAba.innerHTML = "";

    const abas = analise.abas;

    /*
     * O backend retorna objetos com:
     * indice, nome, linha_cabecalho, colunas,
     * mapeamento e previa.
     *
     * O índice representa a posição original da aba
     * dentro do arquivo.
     */

    abas.forEach((aba) => {

        const opcao = document.createElement("option");

        opcao.value = String(aba.indice);

        opcao.textContent = aba.nome || `Planilha ${Number(aba.indice) + 1}`;

        campoAba.appendChild(opcao);

    });

    /*
     * aba_sugerida contém o índice original da planilha.
     * Como o backend pode ordenar as abas por pontuação,
     * não devemos usar esse índice diretamente na posição
     * do array.
     */

    const abaSugerida = abas.find((aba) => {

        return Number(aba.indice) === Number(analise.aba_sugerida);

    });

    const abaInicial = abaSugerida || abas[0];

    campoAba.value = String(abaInicial.indice);

    campoAba.disabled = abas.length <= 1;

}


// =====================================================
// ATUALIZAR CAMPOS DE UMA PLANILHA
// =====================================================

function atualizarCamposDaAba(aba) {

    if (!aba) {
        return;
    }

    const colunas = Array.isArray(aba.colunas)
        ? aba.colunas
        : [];

    preencherLinhaCabecalho(aba);

    preencherOpcoesColunas(colunas);

    preencherMapeamentoSugerido(
        aba.mapeamento || {}
    );

    atualizarPreviaMapeada();

}


// Quando o usuário troca de planilha, os campos,
// sugestões e prévia são atualizados.

campoAba.addEventListener("change", () => {

    const aba = obterAbaSelecionada();

    if (!aba) {

        exibirMensagem(
            "Não foi possível carregar a planilha selecionada.",
            "error"
        );

        return;

    }

    atualizarCamposDaAba(aba);

    ocultarMensagem();

});


// =====================================================
// LINHA DO CABEÇALHO
// =====================================================

function preencherLinhaCabecalho(aba) {

    /*
     * O backend já retorna linha_cabecalho começando em 1.
     * Portanto, não devemos somar nem subtrair 1.
     */

    const linha = Number(aba.linha_cabecalho ?? 1);

    campoCabecalho.value = String(
        Number.isInteger(linha) && linha >= 1 ? linha : 1
    );

    /*
     * O campo permanece editável.
     * O valor informado será enviado ao backend,
     * que utilizará essa linha para iniciar a leitura.
     */

    campoCabecalho.disabled = false;

}


// =====================================================
// OPÇÕES DOS CAMPOS
// =====================================================

function preencherOpcoesColunas(colunas) {

    const camposObrigatorios = [
        campoData,
        campoValor,
        campoRecebido,
        campoPago
    ];

    const camposOpcionais = [
        campoHora,
        campoTipo,
        campoNome,
        campoForma
    ];

    camposObrigatorios.forEach((campo) => {

        preencherSelectColunas(
            campo,
            colunas,
            false
        );

    });

    camposOpcionais.forEach((campo) => {

        preencherSelectColunas(
            campo,
            colunas,
            true
        );

    });

}


function preencherSelectColunas(campo, colunas, opcional) {

    campo.innerHTML = "";

    const opcaoInicial = document.createElement("option");

    opcaoInicial.value = "";

    opcaoInicial.textContent = opcional
        ? "Não utilizar"
        : "Selecione uma coluna";

    campo.appendChild(opcaoInicial);

    colunas.forEach((coluna) => {

        const opcao = document.createElement("option");

        opcao.value = String(coluna.indice);

        opcao.textContent =
            `${coluna.nome} (coluna ${Number(coluna.indice) + 1})`;

        campo.appendChild(opcao);

    });

}


// =====================================================
// APLICAR SUGESTÕES AUTOMÁTICAS
// =====================================================

function preencherMapeamentoSugerido(mapeamento) {

    selecionarColuna(campoData, mapeamento.data);
    selecionarColuna(campoHora, mapeamento.hora);
    selecionarColuna(campoTipo, mapeamento.tipo);
    selecionarColuna(campoNome, mapeamento.nome);
    selecionarColuna(campoForma, mapeamento.forma);

    selecionarColuna(campoValor, mapeamento.valor);
    selecionarColuna(campoRecebido, mapeamento.recebido);
    selecionarColuna(campoPago, mapeamento.pago);

    /*
     * O analisador pode não retornar modo_valor.
     * Nesse caso, verificamos se encontrou uma coluna
     * de recebimento ou pagamento.
     */

    const possuiColunaSeparada =
        mapeamento.recebido !== null &&
        mapeamento.recebido !== undefined
        ||
        mapeamento.pago !== null &&
        mapeamento.pago !== undefined;

    const modoSugerido =
        mapeamento.modo_valor === "separado" ||
        possuiColunaSeparada
            ? "separado"
            : "unico";

    if (modoSugerido === "separado") {

        modoValorSeparado.checked = true;

    } else {

        modoValorUnico.checked = true;

    }

    atualizarModoValor();

}


function selecionarColuna(campo, indice) {

    if (
        indice === null ||
        indice === undefined ||
        indice === ""
    ) {

        campo.value = "";

        return;

    }

    campo.value = String(indice);

}


// =====================================================
// PRÉVIA DOS DADOS
// =====================================================

// =====================================================
// PRÉVIA INTELIGENTE DOS DADOS
// =====================================================

function atualizarPreviaMapeada() {

    const aba = obterAbaSelecionada();

    previewCabecalho.innerHTML = "";
    previewCorpo.innerHTML = "";

    if (!aba) {
        return;
    }

    const colunas = Array.isArray(aba.colunas)
        ? aba.colunas
        : [];

    const amostra = Array.isArray(aba.previa)
        ? aba.previa
        : [];

    const modo = document.querySelector(
        'input[name="modo-valor"]:checked'
    )?.value;

    /*
     * Localiza uma coluna pelo índice original
     * informado pelo backend.
     */

    function obterNomeColuna(indice) {

        if (indice === null || indice === undefined || indice === "") {
            return null;
        }

        const coluna = colunas.find((item) => {

            return Number(item.indice) === Number(indice);

        });

        return coluna ? coluna.nome : null;

    }


    /*
     * Define quais campos serão exibidos
     * na prévia, conforme o mapeamento.
     */

    const camposSelecionados = [];


    function adicionarCampo(campo, titulo) {

        if (!campo || campo.value === "") {
            return;
        }

        const indice = Number(campo.value);

        const nomeColuna = obterNomeColuna(indice);

        if (nomeColuna === null) {
            return;
        }

        camposSelecionados.push({
            indice,
            titulo,
            nomeColuna
        });

    }


    adicionarCampo(campoData, "Data");

    adicionarCampo(campoHora, "Hora");

    adicionarCampo(campoTipo, "Tipo / descrição");

    adicionarCampo(campoNome, "Nome / estabelecimento");

    adicionarCampo(campoForma, "Forma de pagamento");


    /*
     * A apresentação dos valores depende
     * do modo selecionado.
     */

    if (modo === "unico") {

        adicionarCampo(campoValor, "Valor");

    } else if (modo === "separado") {

        adicionarCampo(campoRecebido, "Recebido");

        adicionarCampo(campoPago, "Pago");

    }


    /*
     * Verifica se existe algum campo selecionado.
     */

    if (camposSelecionados.length === 0) {

        const linha = document.createElement("tr");

        const celula = document.createElement("td");

        celula.colSpan = 1;

        celula.textContent =
            "Selecione as colunas acima para visualizar a prévia.";

        linha.appendChild(celula);

        previewCorpo.appendChild(linha);

        return;

    }


    /*
     * Cria os títulos da tabela.
     */

    const linhaCabecalho = document.createElement("tr");

    camposSelecionados.forEach((campo) => {

        const th = document.createElement("th");

        th.textContent = campo.titulo;

        linhaCabecalho.appendChild(th);

    });

    previewCabecalho.appendChild(linhaCabecalho);


    /*
     * Verifica se existem registros de exemplo.
     */

    if (amostra.length === 0) {

        const linha = document.createElement("tr");

        const celula = document.createElement("td");

        celula.colSpan = camposSelecionados.length;

        celula.textContent =
            "Nenhuma linha de exemplo foi encontrada.";

        linha.appendChild(celula);

        previewCorpo.appendChild(linha);

        return;

    }


    /*
     * Exibe até cinco registros.
     * Cada célula utiliza o índice original
     * da coluna dentro da planilha.
     */

    amostra.slice(0, 5).forEach((registro) => {

        const linha = document.createElement("tr");

        camposSelecionados.forEach((campo) => {

            const celula = document.createElement("td");

            const valor = Array.isArray(registro)
                ? registro[campo.indice]
                : null;

            celula.textContent =
                valor === null ||
                valor === undefined ||
                valor === ""
                    ? "-"
                    : String(valor);

            linha.appendChild(celula);

        });

        previewCorpo.appendChild(linha);

    });

}

// =====================================================
// ATUALIZAÇÃO AUTOMÁTICA DA PRÉVIA
// =====================================================

/*
 * Quando o usuário altera qualquer coluna,
 * a tabela de prévia é atualizada.
 */

const camposMapeamento = [
    campoData,
    campoHora,
    campoTipo,
    campoNome,
    campoForma,
    campoValor,
    campoRecebido,
    campoPago
];

camposMapeamento.forEach((campo) => {

    campo.addEventListener("change", () => {

        atualizarPreviaMapeada();

    });

});


/*
 * Quando o usuário altera o modo dos valores,
 * atualizamos tanto os campos visíveis quanto a prévia.
 */

modoValorUnico.addEventListener("change", () => {

    atualizarModoValor();

    atualizarPreviaMapeada();

});


modoValorSeparado.addEventListener("change", () => {

    atualizarModoValor();

    atualizarPreviaMapeada();

});


// =====================================================
// VALIDAR MAPEAMENTO
// =====================================================

function obterMapeamento() {

    if (!analiseAtual) {

        throw new Error(
            "Analise o arquivo antes de confirmar o mapeamento."
        );

    }

    const abaSelecionada = obterAbaSelecionada();

    if (!abaSelecionada) {

        throw new Error(
            "Selecione uma planilha válida."
        );

    }

    const modo = document.querySelector(
        'input[name="modo-valor"]:checked'
    )?.value;

    if (!campoData.value) {

        throw new Error(
            "Selecione a coluna correspondente à data."
        );

    }

    const linhaCabecalho = Number(campoCabecalho.value);

    if (
        !Number.isInteger(linhaCabecalho) ||
        linhaCabecalho < 1
    ) {

        throw new Error(
            "Informe uma linha de cabeçalho válida."
        );

    }

    if (modo === "unico" && !campoValor.value) {

        throw new Error(
            "Selecione a coluna que contém os valores das movimentações."
        );

    }

    if (modo === "separado") {

        if (!campoRecebido.value && !campoPago.value) {

            throw new Error(
                "Selecione pelo menos uma coluna de recebimentos ou pagamentos."
            );

        }

        if (
            campoRecebido.value &&
            campoPago.value &&
            campoRecebido.value === campoPago.value
        ) {

            throw new Error(
                "As colunas de recebimentos e pagamentos precisam ser diferentes."
            );

        }

    }

    const mapeamento = {

        /*
         * O backend espera o índice numérico original da aba.
         */

        aba: Number(abaSelecionada.indice),

        /*
         * A numeração da linha do cabeçalho começa em 1.
         */

        linha_cabecalho: linhaCabecalho,

        data: Number(campoData.value),

        hora: campoHora.value === ""
            ? null
            : Number(campoHora.value),

        tipo: campoTipo.value === ""
            ? null
            : Number(campoTipo.value),

        nome: campoNome.value === ""
            ? null
            : Number(campoNome.value),

        forma: campoForma.value === ""
            ? null
            : Number(campoForma.value),

        modo_valor: modo,

        valor: modo === "unico"
            ? Number(campoValor.value)
            : null,

        recebido: modo === "separado" && campoRecebido.value !== ""
            ? Number(campoRecebido.value)
            : null,

        pago: modo === "separado" && campoPago.value !== ""
            ? Number(campoPago.value)
            : null

    };

    return mapeamento;

}


// =====================================================
// CONFIRMAR MAPEAMENTO E PROCESSAR
// =====================================================

botaoConfirmarMapeamento.addEventListener("click", async () => {

    if (!arquivoAtual || processamentoEmAndamento) {
        return;
    }

    let mapeamento;

    try {

        mapeamento = obterMapeamento();

    } catch (erro) {

        exibirMensagem(
            erro.message,
            "error"
        );

        return;

    }

    await processarExtrato(mapeamento);

});


async function processarExtrato(mapeamento) {

    if (!arquivoAtual) {
        return;
    }

    processamentoEmAndamento = true;

    const formulario = new FormData();

    formulario.append("arquivo", arquivoAtual);

    formulario.append(
        "mapeamento",
        JSON.stringify(mapeamento)
    );

    botaoConfirmarMapeamento.disabled = true;
    botaoCancelarMapeamento.disabled = true;
    botaoRemover.disabled = true;

    botaoConfirmarMapeamento.textContent = "Processando...";

    ocultarMensagem();

    try {

        const resposta = await apiFetch("/api/processar", {
            method: "POST",
            body: formulario
        });

        const dados = await resposta.json();

        if (!resposta.ok) {

            throw new Error(
                dados.detail || "Não foi possível processar o arquivo."
            );

        }

        if (!dados.sucesso || !dados.job_id) {

            throw new Error(
                "O processamento não foi concluído corretamente."
            );

        }

        atualizarDashboard(dados);

        atualizarResultado(dados);

        await carregarHistorico(dados.job_id);

        await carregarExtratoCompleto(dados.job_id);

        extratoSelecionado = dados.job_id;

        tituloExtratoSelecionado.textContent =
            dados.nome_original ||
            dados.arquivo ||
            arquivoAtual.name;

        descricaoExtratoSelecionado.textContent =
            `${formatarNumero(dados.movimentacoes)} movimentações`;

        atualizarExtratoSelecionado(dados.job_id);

        limparMapeamento();

        exibirMensagem(
            dados.mensagem || "Extrato processado com sucesso.",
            "success"
        );

    } catch (erro) {

        exibirMensagem(
            erro.message || "Erro inesperado durante o processamento.",
            "error"
        );

    } finally {

        processamentoEmAndamento = false;

        botaoConfirmarMapeamento.disabled = false;
        botaoCancelarMapeamento.disabled = false;
        botaoRemover.disabled = false;

        botaoConfirmarMapeamento.textContent =
            "Confirmar e processar";

    }

}


// =====================================================
// DASHBOARD
// =====================================================

function atualizarDashboard(dados) {

    document.getElementById("total-recebido").textContent =
        formatarMoeda(dados.total_recebido);

    document.getElementById("total-pago").textContent =
        formatarMoeda(dados.total_pago);

    document.getElementById("saldo").textContent =
        formatarMoeda(dados.saldo);

    document.getElementById("movimentacoes").textContent =
        formatarNumero(dados.movimentacoes);

}


function atualizarResultado(dados) {

    document.getElementById("resultado-vazio")
        .classList.add("hidden");

    document.getElementById("resultado-sucesso")
        .classList.remove("hidden");

    document.getElementById("status-processamento").textContent =
        "Processado com sucesso";

    document.getElementById("status-processamento")
        .className = "status-badge success";

    const nomePlanilha =
        dados.nome_saida ||
        dados.arquivo ||
        "extrato_organizado.xlsx";

    document.getElementById("nome-planilha").textContent =
        nomePlanilha;

    const linhasIgnoradas = Array.isArray(dados.linhas_ignoradas)
        ? dados.linhas_ignoradas.length
        : 0;

    document.getElementById("linhas-ignoradas").textContent =
        formatarNumero(linhasIgnoradas);

    const linkDownload = document.getElementById("baixar-planilha");

    linkDownload.href = apiUrl(`/api/download/${dados.job_id}`);

    linkDownload.setAttribute("download", nomePlanilha);

}


// =====================================================
// HISTÓRICO DE EXTRATOS
// =====================================================

async function carregarHistorico(selecionarId = null) {

    try {

        const resposta = await apiFetch("/api/extratos");

        const dados = await resposta.json();

        if (!resposta.ok) {

            throw new Error(
                dados.detail || "Não foi possível carregar o histórico."
            );

        }

        const extratos = Array.isArray(dados)
            ? dados
            : Array.isArray(dados.extratos)
                ? dados.extratos
                : [];

        const extratosOrdenados = [...extratos].sort((a, b) => {

            const dataA = new Date(
                a.data_importacao || 0
            ).getTime() || 0;

            const dataB = new Date(
                b.data_importacao || 0
            ).getTime() || 0;

            return dataB - dataA;

        });

        renderizarHistorico(extratosOrdenados, dados.total);

        if (extratosOrdenados.length > 0) {

            atualizarDashboard(extratosOrdenados[0]);

        } else {

            atualizarDashboard({
                total_recebido: 0,
                total_pago: 0,
                saldo: 0,
                movimentacoes: 0
            });

        }

        if (selecionarId) {
            atualizarExtratoSelecionado(selecionarId);
        }

    } catch (erro) {

        listaExtratos.innerHTML = "";

        contadorExtratos.textContent = "Erro ao carregar";

        const mensagemErro = document.createElement("div");

        mensagemErro.className = "empty-tab";
        mensagemErro.textContent = erro.message;

        listaExtratos.appendChild(mensagemErro);

    }

}


function atualizarExtratoSelecionado(jobId) {

    document.querySelectorAll(".history-item").forEach((item) => {

        item.classList.toggle(
            "selected",
            item.dataset.jobId === String(jobId)
        );

    });

}


function renderizarHistorico(extratos, totalInformado = null) {

    listaExtratos.innerHTML = "";

    const total = totalInformado !== null &&
        totalInformado !== undefined
        ? Number(totalInformado)
        : extratos.length;

    contadorExtratos.textContent =
        `${formatarNumero(total)} ${total === 1 ? "extrato" : "extratos"}`;

    if (extratos.length === 0) {

        const vazio = document.createElement("div");

        vazio.className = "empty-tab";
        vazio.textContent =
            "Nenhum extrato foi importado até o momento.";

        listaExtratos.appendChild(vazio);

        return;

    }

    extratos.forEach((extrato) => {

        const jobId = extrato.job_id;

        const arquivo =
            extrato.nome_original ||
            extrato.arquivo ||
            "Extrato sem nome";

        const totalMovimentacoes =
            extrato.movimentacoes ??
            extrato.total_movimentacoes ??
            0;

        const card = document.createElement("article");

        card.className = "history-item";
        card.dataset.jobId = String(jobId);

        const informacoes = document.createElement("div");

        informacoes.className = "history-info";

        const nome = document.createElement("strong");
        nome.textContent = arquivo;

        const dataElemento = document.createElement("span");

        dataElemento.textContent =
            formatarDataImportacao(extrato.data_importacao);

        informacoes.appendChild(nome);
        informacoes.appendChild(dataElemento);


        const metricas = document.createElement("div");

        metricas.className = "history-metrics";

        metricas.appendChild(
            criarMetrica(
                "Movimentações",
                formatarNumero(totalMovimentacoes)
            )
        );

        metricas.appendChild(
            criarMetrica(
                "Recebido",
                formatarMoeda(extrato.total_recebido)
            )
        );

        metricas.appendChild(
            criarMetrica(
                "Pago",
                formatarMoeda(extrato.total_pago)
            )
        );

        metricas.appendChild(
            criarMetrica(
                "Saldo",
                formatarMoeda(extrato.saldo)
            )
        );


        const acoes = document.createElement("div");

        acoes.className = "history-actions";


        const botaoVisualizar = document.createElement("button");

        botaoVisualizar.type = "button";
        botaoVisualizar.className = "secondary-button";
        botaoVisualizar.textContent = "Ver movimentações";

        botaoVisualizar.addEventListener("click", () => {

            selecionarExtrato(
                jobId,
                arquivo,
                totalMovimentacoes
            );

        });


        const botaoOriginal = document.createElement("button");

        botaoOriginal.type = "button";
        botaoOriginal.className = "secondary-button";
        botaoOriginal.textContent = "Baixar original";

        botaoOriginal.addEventListener("click", () => {

            baixarArquivo(apiUrl(`/api/download/original/${jobId}`));

        });


        const botaoXLSX = document.createElement("button");

        botaoXLSX.type = "button";
        botaoXLSX.className = "secondary-button";
        botaoXLSX.textContent = "Baixar XLSX";

        botaoXLSX.addEventListener("click", () => {

            baixarArquivo(apiUrl(`/api/download/${jobId}`));

        });


        const botaoExcluir = document.createElement("button");

        botaoExcluir.type = "button";
        botaoExcluir.className = "delete-button";
        botaoExcluir.textContent = "Excluir";

        botaoExcluir.addEventListener("click", () => {

            excluirExtrato(jobId, arquivo);

        });


        acoes.appendChild(botaoVisualizar);
        acoes.appendChild(botaoOriginal);
        acoes.appendChild(botaoXLSX);
        acoes.appendChild(botaoExcluir);


        card.appendChild(informacoes);
        card.appendChild(metricas);
        card.appendChild(acoes);

        if (String(jobId) === String(extratoSelecionado)) {
            card.classList.add("selected");
        }

        listaExtratos.appendChild(card);

    });

}


function criarMetrica(rotulo, valor) {

    const bloco = document.createElement("div");

    bloco.className = "history-metric";

    const titulo = document.createElement("span");
    titulo.textContent = rotulo;

    const conteudo = document.createElement("strong");
    conteudo.textContent = valor;

    bloco.appendChild(titulo);
    bloco.appendChild(conteudo);

    return bloco;

}


// =====================================================
// SELEÇÃO DE EXTRATO
// =====================================================

async function selecionarExtrato(jobId, arquivo, quantidade) {

    try {

        await carregarExtratoCompleto(jobId);

        extratoSelecionado = jobId;

        tituloExtratoSelecionado.textContent = arquivo;

        descricaoExtratoSelecionado.textContent =
            `${formatarNumero(quantidade)} movimentações`;

        atualizarExtratoSelecionado(jobId);

        ativarAba("completo");

    } catch (erro) {

        exibirMensagem(
            erro.message || "Não foi possível abrir este extrato.",
            "error"
        );

    }

}


// =====================================================
// DOWNLOAD DE ARQUIVOS
// =====================================================

function baixarArquivo(url) {

    const link = document.createElement("a");

    link.href = url;
    link.style.display = "none";

    document.body.appendChild(link);

    link.click();

    link.remove();

}


// =====================================================
// EXCLUSÃO DE EXTRATOS
// =====================================================

async function excluirExtrato(jobId, arquivo) {

    const confirmar = window.confirm(
        `Deseja realmente excluir o extrato "${arquivo}"?\n\n` +
        "O arquivo original e a planilha organizada também serão excluídos."
    );

    if (!confirmar) {
        return;
    }

    try {

        const resposta = await apiFetch(`/api/extratos/${jobId}`, {
            method: "DELETE"
        });

        const dados = await resposta.json();

        if (!resposta.ok) {

            throw new Error(
                dados.detail || "Não foi possível excluir o extrato."
            );

        }

        if (String(extratoSelecionado) === String(jobId)) {

            extratoSelecionado = null;

            limparMovimentacoes();

            tituloExtratoSelecionado.textContent = "Movimentações";

            descricaoExtratoSelecionado.textContent =
                "Selecione um extrato para consultar suas movimentações.";

        }

        await carregarHistorico();

        exibirMensagem(
            dados.mensagem || "Extrato excluído com sucesso.",
            "success"
        );

    } catch (erro) {

        exibirMensagem(
            erro.message || "Erro ao excluir o extrato.",
            "error"
        );

    }

}


// =====================================================
// LIMPAR VISUALIZAÇÕES
// =====================================================

function limparMovimentacoes() {

    movimentacoesCompletas = [];
    movimentacoesFiltradas = [];
    movimentacoesRecebidas = [];

    paginaAtual = 1;
    paginaRecebidosAtual = 1;

    campoFiltroCompleto.value = "";

    renderizarTabelaCompleta();
    renderizarRecebidos();
    renderizarResumo([]);

}


// =====================================================
// CARREGAR MOVIMENTAÇÕES DO EXTRATO
// =====================================================

async function carregarExtratoCompleto(jobId) {

    const resposta = await apiFetch(`/api/extratos/${jobId}`);

    const dados = await resposta.json();

    if (!resposta.ok) {

        throw new Error(
            dados.detail || "Não foi possível carregar as movimentações."
        );

    }

    movimentacoesCompletas = Array.isArray(dados.movimentacoes)
        ? dados.movimentacoes
        : [];

    campoFiltroCompleto.value = "";

    paginaAtual = 1;
    paginaRecebidosAtual = 1;

    aplicarFiltroCompleto();

    movimentacoesRecebidas = movimentacoesCompletas.filter((item) => {

        return Number(item.recebido) > 0;

    });

    renderizarRecebidos();

    renderizarResumo(movimentacoesCompletas);

}


// =====================================================
// ABA RECEBIDOS
// =====================================================

function renderizarRecebidos() {

    tabelaRecebidos.innerHTML = "";
    paginacaoRecebidos.innerHTML = "";

    const totalRegistros = movimentacoesRecebidas.length;

    contadorRecebidos.textContent =
        `${formatarNumero(totalRegistros)} recebimentos encontrados`;

    if (totalRegistros === 0) {

        const linha = document.createElement("tr");

        const celula = document.createElement("td");

        celula.colSpan = 5;

        celula.textContent =
            "Nenhum recebimento encontrado neste extrato.";

        linha.appendChild(celula);

        tabelaRecebidos.appendChild(linha);

        return;

    }

    const totalPaginas = Math.ceil(
        totalRegistros / ITENS_POR_PAGINA
    );

    if (paginaRecebidosAtual > totalPaginas) {
        paginaRecebidosAtual = totalPaginas;
    }

    const inicio =
        (paginaRecebidosAtual - 1) * ITENS_POR_PAGINA;

    const fim = inicio + ITENS_POR_PAGINA;

    const registrosPagina = movimentacoesRecebidas.slice(
        inicio,
        fim
    );

    registrosPagina.forEach((item) => {

        const linha = document.createElement("tr");

        linha.appendChild(criarCelula(item.data));
        linha.appendChild(criarCelula(item.hora));
        linha.appendChild(criarCelula(item.nome));
        linha.appendChild(criarCelula(item.forma));
        linha.appendChild(criarCelula(formatarMoeda(item.recebido)));

        tabelaRecebidos.appendChild(linha);

    });

    renderizarPaginacaoRecebidos(totalPaginas);

}


// =====================================================
// PAGINAÇÃO DOS RECEBIDOS
// =====================================================

function renderizarPaginacaoRecebidos(totalPaginas) {

    paginacaoRecebidos.innerHTML = "";

    if (totalPaginas <= 1) {
        return;
    }

    const botaoAnterior = document.createElement("button");

    botaoAnterior.type = "button";
    botaoAnterior.textContent = "Anterior";
    botaoAnterior.disabled = paginaRecebidosAtual === 1;

    botaoAnterior.addEventListener("click", () => {

        if (paginaRecebidosAtual > 1) {

            paginaRecebidosAtual--;

            renderizarRecebidos();

        }

    });

    paginacaoRecebidos.appendChild(botaoAnterior);


    const indicador = document.createElement("span");

    indicador.textContent =
        `Página ${paginaRecebidosAtual} de ${totalPaginas}`;

    paginacaoRecebidos.appendChild(indicador);


    const botaoProximo = document.createElement("button");

    botaoProximo.type = "button";
    botaoProximo.textContent = "Próxima";

    botaoProximo.disabled =
        paginaRecebidosAtual === totalPaginas;

    botaoProximo.addEventListener("click", () => {

        if (paginaRecebidosAtual < totalPaginas) {

            paginaRecebidosAtual++;

            renderizarRecebidos();

        }

    });

    paginacaoRecebidos.appendChild(botaoProximo);

}


// =====================================================
// ABA RESUMO
// =====================================================

function renderizarResumo(registros) {

    const totalRecebido = registros.reduce(
        (total, item) => total + (Number(item.recebido) || 0),
        0
    );

    const totalPago = registros.reduce(
        (total, item) => total + (Number(item.pago) || 0),
        0
    );

    const saldo = totalRecebido - totalPago;

    const quantidadeRecebimentos = registros.filter(
        (item) => Number(item.recebido) > 0
    ).length;


    resumoTotalRecebido.textContent =
        formatarMoeda(totalRecebido);

    resumoTotalPago.textContent =
        formatarMoeda(totalPago);

    resumoSaldo.textContent =
        formatarMoeda(saldo);

    resumoMovimentacoes.textContent =
        formatarNumero(registros.length);

    resumoQuantidadeRecebimentos.textContent =
        formatarNumero(quantidadeRecebimentos);


    renderizarResumoMensal(registros);

}


// =====================================================
// RESUMO MENSAL
// =====================================================

function renderizarResumoMensal(registros) {

    tabelaResumoMensal.innerHTML = "";

    if (registros.length === 0) {

        const linha = document.createElement("tr");

        const celula = document.createElement("td");

        celula.colSpan = 5;

        celula.textContent =
            "Não existem movimentações para gerar o resumo.";

        linha.appendChild(celula);

        tabelaResumoMensal.appendChild(linha);

        return;

    }

    const resumoPorMes = new Map();

    registros.forEach((item) => {

        const data = converterData(item.data);

        if (!data) {
            return;
        }

        const ano = data.getFullYear();
        const mes = data.getMonth() + 1;

        const chave = `${ano}-${String(mes).padStart(2, "0")}`;

        if (!resumoPorMes.has(chave)) {

            resumoPorMes.set(chave, {
                ano,
                mes,
                recebido: 0,
                pago: 0,
                movimentacoes: 0
            });

        }

        const resumo = resumoPorMes.get(chave);

        resumo.recebido += Number(item.recebido) || 0;
        resumo.pago += Number(item.pago) || 0;
        resumo.movimentacoes++;

    });


    const meses = Array.from(resumoPorMes.values()).sort((a, b) => {

        if (a.ano !== b.ano) {
            return b.ano - a.ano;
        }

        return b.mes - a.mes;

    });


    if (meses.length === 0) {

        const linha = document.createElement("tr");

        const celula = document.createElement("td");

        celula.colSpan = 5;

        celula.textContent =
            "Não foi possível identificar as datas das movimentações.";

        linha.appendChild(celula);

        tabelaResumoMensal.appendChild(linha);

        return;

    }


    meses.forEach((mes) => {

        const linha = document.createElement("tr");

        const nomeMes = new Date(
            mes.ano,
            mes.mes - 1,
            1
        ).toLocaleDateString("pt-BR", {
            month: "long",
            year: "numeric"
        });

        const saldo = mes.recebido - mes.pago;

        linha.appendChild(criarCelula(
            nomeMes.charAt(0).toUpperCase() + nomeMes.slice(1)
        ));

        linha.appendChild(criarCelula(
            formatarMoeda(mes.recebido)
        ));

        linha.appendChild(criarCelula(
            formatarMoeda(mes.pago)
        ));

        linha.appendChild(criarCelula(
            formatarMoeda(saldo)
        ));

        linha.appendChild(criarCelula(
            formatarNumero(mes.movimentacoes)
        ));

        tabelaResumoMensal.appendChild(linha);

    });

}


// =====================================================
// PESQUISA NAS MOVIMENTAÇÕES
// =====================================================

function aplicarFiltroCompleto() {

    const termo = campoFiltroCompleto.value
        .trim()
        .toLowerCase();

    movimentacoesFiltradas = movimentacoesCompletas.filter((item) => {

        const campos = [
            item.data,
            item.hora,
            item.tipo,
            item.nome,
            item.forma,
            item.recebido,
            item.pago
        ];

        return campos.some((valor) =>
            String(valor ?? "").toLowerCase().includes(termo)
        );

    });

    paginaAtual = 1;

    renderizarTabelaCompleta();

}


campoFiltroCompleto.addEventListener("input", () => {

    aplicarFiltroCompleto();

});


// =====================================================
// TABELA DE MOVIMENTAÇÕES COMPLETAS
// =====================================================

function criarCelula(valor) {

    const celula = document.createElement("td");

    celula.textContent =
        valor === null || valor === undefined || valor === ""
            ? "-"
            : valor;

    return celula;

}


function renderizarTabelaCompleta() {

    tabelaCompleta.innerHTML = "";

    paginacaoCompleta.innerHTML = "";

    const totalRegistros = movimentacoesFiltradas.length;

    const totalPaginas = Math.ceil(
        totalRegistros / ITENS_POR_PAGINA
    );

    contadorCompleto.textContent =
        `${formatarNumero(totalRegistros)} movimentações encontradas`;

    if (totalRegistros === 0) {

        const linha = document.createElement("tr");

        const celula = document.createElement("td");

        celula.colSpan = 7;

        celula.textContent =
            "Nenhuma movimentação encontrada.";

        linha.appendChild(celula);

        tabelaCompleta.appendChild(linha);

        return;

    }

    if (paginaAtual > totalPaginas) {
        paginaAtual = totalPaginas;
    }

    const inicio = (paginaAtual - 1) * ITENS_POR_PAGINA;

    const fim = inicio + ITENS_POR_PAGINA;

    const registrosPagina = movimentacoesFiltradas.slice(
        inicio,
        fim
    );

    registrosPagina.forEach((item) => {

        const linha = document.createElement("tr");

        linha.appendChild(criarCelula(item.data));
        linha.appendChild(criarCelula(item.hora));
        linha.appendChild(criarCelula(item.tipo));
        linha.appendChild(criarCelula(item.nome));
        linha.appendChild(criarCelula(item.forma));

        linha.appendChild(
            criarCelula(formatarMoeda(item.recebido))
        );

        linha.appendChild(
            criarCelula(formatarMoeda(item.pago))
        );

        tabelaCompleta.appendChild(linha);

    });

    renderizarPaginacao(totalPaginas);

}


// =====================================================
// PAGINAÇÃO DO EXTRATO COMPLETO
// =====================================================

function renderizarPaginacao(totalPaginas) {

    paginacaoCompleta.innerHTML = "";

    if (totalPaginas <= 1) {
        return;
    }

    const botaoAnterior = document.createElement("button");

    botaoAnterior.type = "button";
    botaoAnterior.textContent = "Anterior";
    botaoAnterior.disabled = paginaAtual === 1;

    botaoAnterior.addEventListener("click", () => {

        if (paginaAtual > 1) {

            paginaAtual--;

            renderizarTabelaCompleta();

        }

    });

    paginacaoCompleta.appendChild(botaoAnterior);


    const indicador = document.createElement("span");

    indicador.textContent =
        `Página ${paginaAtual} de ${totalPaginas}`;

    paginacaoCompleta.appendChild(indicador);


    const botaoProximo = document.createElement("button");

    botaoProximo.type = "button";
    botaoProximo.textContent = "Próxima";

    botaoProximo.disabled = paginaAtual === totalPaginas;

    botaoProximo.addEventListener("click", () => {

        if (paginaAtual < totalPaginas) {

            paginaAtual++;

            renderizarTabelaCompleta();

        }

    });

    paginacaoCompleta.appendChild(botaoProximo);

}


// =====================================================
// NAVEGAÇÃO ENTRE SEÇÕES
// =====================================================

const botoesNavegacao = document.querySelectorAll(".nav-item");

const secoes = document.querySelectorAll(".content-section");


botoesNavegacao.forEach((botao) => {

    botao.addEventListener("click", () => {

        const secaoSelecionada = botao.dataset.section;

        botoesNavegacao.forEach((item) => {
            item.classList.remove("active");
        });

        botao.classList.add("active");

        secoes.forEach((secao) => {
            secao.classList.add("hidden");
        });

        document.getElementById(secaoSelecionada)
            .classList.remove("hidden");

        if (secaoSelecionada === "extratos") {
            carregarHistorico(extratoSelecionado);
        }

    });

});


// =====================================================
// NAVEGAÇÃO ENTRE ABAS
// =====================================================

const botoesAbas = document.querySelectorAll(".tab-button");

const conteudosAbas = document.querySelectorAll(".tab-content");


function ativarAba(abaSelecionada) {

    botoesAbas.forEach((botao) => {

        botao.classList.toggle(
            "active",
            botao.dataset.tab === abaSelecionada
        );

    });

    conteudosAbas.forEach((conteudo) => {

        conteudo.classList.toggle(
            "active",
            conteudo.id === abaSelecionada
        );

    });

}


botoesAbas.forEach((botao) => {

    botao.addEventListener("click", () => {

        ativarAba(botao.dataset.tab);

    });

});


// =====================================================
// INICIALIZAÇÃO
// =====================================================

document.addEventListener("DOMContentLoaded", () => {

    atualizarModoValor();

    loginForm.addEventListener(
        "submit",
        realizarLogin
    );

logoutButton.addEventListener(
        "click",
        realizarLogout
    );

    verificarSessao();

});

// =====================================================
// MODO CLARO E MODO ESCURO
// =====================================================

const botaoTema = document.getElementById("theme-toggle");
const iconeTema = document.getElementById("theme-icon");
const textoTema = document.getElementById("theme-text");

const CHAVE_TEMA = "organizador-extratos-tema";


function aplicarTema(tema) {

    document.documentElement.setAttribute("data-theme", tema);

    const temaEscuro = tema === "dark";

    if (iconeTema) {
        iconeTema.textContent = temaEscuro ? "☀" : "☾";
    }

    if (textoTema) {
        textoTema.textContent = temaEscuro
            ? "Modo claro"
            : "Modo escuro";
    }

    if (botaoTema) {

        const descricao = temaEscuro
            ? "Ativar modo claro"
            : "Ativar modo escuro";

        botaoTema.setAttribute("aria-label", descricao);
        botaoTema.setAttribute("title", descricao);

    }

    localStorage.setItem(CHAVE_TEMA, tema);

}


function carregarTema() {

    const temaSalvo = localStorage.getItem(CHAVE_TEMA);

    const temaInicial = temaSalvo === "dark"
        ? "dark"
        : "light";

    aplicarTema(temaInicial);

}


if (botaoTema) {

    botaoTema.addEventListener("click", () => {

        const temaAtual = document.documentElement.getAttribute(
            "data-theme"
        );

        const novoTema = temaAtual === "dark"
            ? "light"
            : "dark";

        aplicarTema(novoTema);

    });

}

carregarTema();
