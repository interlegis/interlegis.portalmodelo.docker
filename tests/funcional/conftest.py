# -*- coding: utf-8 -*-
"""Configuracao dos testes funcionais do Portal Modelo (Playwright).

Veja README.md nesta pasta.
"""
import datetime
import os
import re
from urllib.parse import urlsplit

import pytest
from playwright.sync_api import sync_playwright

AGORA = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")


def pytest_addoption(parser):
    grupo = parser.getgroup("portal")
    grupo.addoption("--portal", required=True,
                    help="URL do site Plone, ex.: http://localhost:18100/pasta/portal")
    grupo.addoption("--usuario", default=os.environ.get("PM_USUARIO", "teste-funcional"),
                    help="usuario com papel Manager (padrao: teste-funcional)")
    grupo.addoption("--senha", default=os.environ.get("PM_SENHA", "teste-funcional"),
                    help="senha do usuario")
    grupo.addoption("--resultados", default=None,
                    help="pasta para screenshots e erros de JavaScript "
                         "(padrao: tests/funcional/resultados/<data-hora>)")
    grupo.addoption("--mostrar", action="store_true",
                    help="abre o navegador na tela, em vez de rodar sem janela")


@pytest.fixture(scope="session")
def portal(pytestconfig):
    return pytestconfig.getoption("portal").rstrip("/")


@pytest.fixture(scope="session")
def resultados(pytestconfig):
    pasta = pytestconfig.getoption("resultados") or os.path.join(
        os.path.dirname(__file__), "resultados", AGORA)
    os.makedirs(os.path.join(pasta, "telas"), exist_ok=True)
    return pasta


@pytest.fixture(scope="session")
def erros_js(resultados):
    """Erros de JavaScript e respostas HTTP >= 400 do portal, de todas as
    paginas, gravados em erros-js.txt.

    Nao fazem os testes falharem: os portais tem erros conhecidos (ex.:
    imagens que nao existem mais). Compare o arquivo entre a versao antiga
    e a nova.
    """
    erros = []
    yield erros
    with open(os.path.join(resultados, "erros-js.txt"), "w") as f:
        for url, msg in erros:
            f.write("%s\t%s\n" % (url, msg.replace("\n", " ")))


@pytest.fixture(scope="session")
def metricas(resultados):
    """metricas(pagina, dict): grava as medidas da pagina em metricas.txt."""
    linhas = []
    yield lambda nome, medidas: linhas.append("%s\t%s" % (nome, " ".join(
        "%s=%s" % item for item in sorted(medidas.items()))))
    with open(os.path.join(resultados, "metricas.txt"), "w") as f:
        f.write("\n".join(sorted(linhas)) + "\n")


@pytest.fixture(scope="session")
def navegador(pytestconfig):
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=not pytestconfig.getoption("mostrar"))
        yield browser
        browser.close()


def _nova_pagina(navegador, erros_js, portal):
    """Pagina que so acessa o servidor do portal.

    Requisicoes a outros servidores (redes sociais, videos, fontes) sao
    bloqueadas: os testes nao dependem da internet e os erros de
    JavaScript registrados sao so os do portal.
    """
    origem = urlsplit(portal)[:2]
    contexto = navegador.new_context(viewport={"width": 1280, "height": 900},
                                     locale="pt-BR")
    contexto.set_default_timeout(60000)
    contexto.route("**/*", lambda rota: rota.continue_()
                   if urlsplit(rota.request.url)[:2] == origem else rota.abort())
    pagina = contexto.new_page()
    pagina.on("pageerror", lambda e: erros_js.append((pagina.url, str(e))))
    pagina.on("console", lambda m: m.type == "error"
              and not m.text.startswith("Failed to load resource")
              and erros_js.append((pagina.url, "console: " + m.text)))
    pagina.on("response", lambda r: r.status >= 400
              and urlsplit(r.url)[:2] == origem
              and erros_js.append((pagina.url, "HTTP %s %s" % (r.status, r.url))))
    return pagina


@pytest.fixture(scope="session")
def editor(navegador, erros_js, portal, pytestconfig):
    """Pagina com o usuario de teste logado pelo formulario de login."""
    pagina = _nova_pagina(navegador, erros_js, portal)
    pagina.goto(portal + "/login_form")
    pagina.fill("#__ac_name", pytestconfig.getoption("usuario"))
    pagina.fill("#__ac_password", pytestconfig.getoption("senha"))
    pagina.click("form#login_form input[type=submit]")
    pagina.wait_for_load_state("networkidle")
    yield pagina
    pagina.context.close()


@pytest.fixture(scope="session")
def visitante(navegador, erros_js, portal):
    """Pagina de um visitante anonimo."""
    pagina = _nova_pagina(navegador, erros_js, portal)
    yield pagina
    pagina.context.close()


@pytest.fixture(scope="session")
def tela(resultados):
    """tela(pagina, nome): salva um screenshot da pagina inteira."""
    def salvar(pagina, nome):
        nome = re.sub(r"[^a-z0-9-]+", "-", nome.lower()).strip("-")
        pagina.screenshot(path=os.path.join(resultados, "telas", nome + ".png"),
                          full_page=True)
    return salvar


@pytest.fixture(scope="session")
def estado():
    """Dados compartilhados entre os testes de um arquivo (URLs criadas)."""
    return {"sufixo": AGORA}
