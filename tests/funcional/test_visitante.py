# -*- coding: utf-8 -*-
"""Paginas principais vistas por um visitante: capa e secoes do menu.

Para cada pagina, salva um screenshot em telas/ e grava em metricas.txt
quantas tiles, imagens, imagens quebradas e links ela tem. Compare esses
arquivos entre a versao antiga e a nova: um erro numa tile do
collective.cover, por exemplo, nao muda o status da pagina, mas some com
a tile.
"""
import pytest

MAX_SECOES = 12

MEDIR = """() => {
    const imgs = [...document.images];
    return {
        tiles: document.querySelectorAll('.tile-content').length,
        imagens: imgs.length,
        imagens_quebradas: imgs.filter(i => i.complete && i.naturalWidth === 0).length,
        links: document.querySelectorAll('a[href]').length,
        capa_cover: document.body.className.indexOf('portaltype-collective-cover-content') >= 0,
    };
}"""


def visitar(visitante, url, nome, tela, metricas):
    resposta = visitante.goto(url)
    visitante.wait_for_load_state("networkidle")
    assert resposta.status < 400, "%s respondeu %s" % (url, resposta.status)
    medidas = visitante.evaluate(MEDIR)
    metricas(nome, medidas)
    tela(visitante, nome)
    if medidas["capa_cover"]:
        assert medidas["tiles"] > 0, "capa do collective.cover sem nenhuma tile"
    return medidas


def test_capa(visitante, portal, tela, metricas):
    visitar(visitante, portal, "capa", tela, metricas)


def secoes(visitante, portal):
    visitante.goto(portal)
    links = visitante.eval_on_selector_all(
        "#main-navigation a, #portal-globalnav a, nav a",
        "els => els.map(e => e.href)")
    vistos = []
    for href in links:
        href = href.split("#")[0].split("?")[0].rstrip("/")
        if href.startswith(portal + "/") and href not in vistos:
            vistos.append(href)
    return vistos[:MAX_SECOES]


def pytest_generate_tests(metafunc):
    if "indice_secao" in metafunc.fixturenames:
        metafunc.parametrize("indice_secao", range(MAX_SECOES))


def test_secao(visitante, portal, tela, metricas, indice_secao, request):
    lista = getattr(request.config, "_secoes", None)
    if lista is None:
        lista = request.config._secoes = secoes(visitante, portal)
    if indice_secao >= len(lista):
        pytest.skip("o menu tem menos de %d seções" % (indice_secao + 1))
    url = lista[indice_secao]
    visitar(visitante, url, "secao-" + url[len(portal) + 1:], tela, metricas)
