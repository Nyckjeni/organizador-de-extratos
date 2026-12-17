const CACHE_NAME = "meu-extrato-v3";

const ARQUIVOS_ESTATICOS = [
    "./",
    "./index.html",
    "./manifest.json",
    "./static/css/style.css",
    "./static/js/script.js",
    "./static/icons/icon-192.png",
    "./static/icons/icon-512.png"
];

const URLS_ESTATICAS = ARQUIVOS_ESTATICOS.map(
    (arquivo) => new URL(arquivo, self.registration.scope)
);

const URL_INDEX = new URL("./index.html", self.registration.scope).href;

self.addEventListener("install", (evento) => {
    evento.waitUntil(
        caches.open(CACHE_NAME).then((cache) => {
            return cache.addAll(URLS_ESTATICAS);
        })
    );

    self.skipWaiting();
});

self.addEventListener("activate", (evento) => {
    evento.waitUntil(
        caches.keys().then((nomes) => {
            return Promise.all(
                nomes
                    .filter(
                        (nome) =>
                            nome.startsWith("meu-extrato-") &&
                            nome !== CACHE_NAME
                    )
                    .map((nome) => caches.delete(nome))
            );
        })
    );

    self.clients.claim();
});

self.addEventListener("fetch", (evento) => {
    const requisicao = evento.request;
    const url = new URL(requisicao.url);

    if (requisicao.method !== "GET") {
        return;
    }

    if (url.origin !== self.location.origin) {
        return;
    }

    // Navegação: tenta acessar a página pela rede.
    // Se estiver offline, utiliza somente o HTML armazenado.
    if (requisicao.mode === "navigate") {
        evento.respondWith(
            fetch(requisicao)
                .then((resposta) => {
                    if (resposta.ok) {
                        const copia = resposta.clone();

                        caches.open(CACHE_NAME)
                            .then((cache) => {
                                return cache.put(URL_INDEX, copia);
                            })
                            .catch((erro) => {
                                console.error(
                                    "PWA: Erro ao armazenar a página em cache.",
                                    erro
                                );
                            });
                    }

                    return resposta;
                })
                .catch(async () => {
                    return (
                        await caches.match(URL_INDEX) ||
                        new Response(
                            "Aplicação temporariamente indisponível.",
                            {
                                status: 503,
                                headers: {
                                    "Content-Type": "text/plain; charset=utf-8"
                                }
                            }
                        )
                    );
                })
        );

        return;
    }

    // Somente os arquivos estáticos conhecidos podem ser armazenados.
    const urlEstatica = URLS_ESTATICAS.find(
        (arquivo) => arquivo.pathname === url.pathname
    );

    if (!urlEstatica) {
        return;
    }

    evento.respondWith(
        caches.open(CACHE_NAME).then(async (cache) => {
            const arquivoEmCache = await cache.match(urlEstatica.href);

            if (arquivoEmCache) {
                return arquivoEmCache;
            }

            try {
                const resposta = await fetch(requisicao);

                if (resposta.ok) {
                    await cache.put(urlEstatica.href, resposta.clone());
                }

                return resposta;
            } catch {
                return new Response(
                    "Arquivo temporariamente indisponível.",
                    {
                        status: 503,
                        headers: {
                            "Content-Type": "text/plain; charset=utf-8"
                        }
                    }
                );
            }
        })
    );
});