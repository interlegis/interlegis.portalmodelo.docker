# -*- coding: utf-8 -*-
"""Funcoes usadas pelos testes funcionais."""
import struct
import zlib


def png(largura=400, altura=300):
    """PNG em degrade, para upload (sem depender de bibliotecas de imagem)."""
    linhas = b"".join(
        b"\x00" + b"".join(bytes((x * 255 // largura, y * 255 // altura, 128))
                           for x in range(largura))
        for y in range(altura))

    def bloco(tipo, dados):
        return (struct.pack(">I", len(dados)) + tipo + dados +
                struct.pack(">I", zlib.crc32(tipo + dados) & 0xffffffff))
    return (b"\x89PNG\r\n\x1a\n" +
            bloco(b"IHDR", struct.pack(">IIBBBBB", largura, altura, 8, 2, 0, 0, 0)) +
            bloco(b"IDAT", zlib.compress(linhas)) + bloco(b"IEND", b""))


PDF = (b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n"
       b"2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
       b"3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]>>endobj\n"
       b"trailer<</Root 1 0 R>>\n%%EOF\n")


def abrir(pagina, url):
    resposta = pagina.goto(url)
    pagina.wait_for_load_state("networkidle")
    assert resposta.status < 400, "%s respondeu %s" % (url, resposta.status)
    return resposta


def texto_rico(pagina, html):
    """Preenche o campo de texto, pelo TinyMCE se ele estiver ativo."""
    pagina.wait_for_load_state("networkidle")
    usou_tinymce = pagina.evaluate(
        """(html) => {
            if (window.tinyMCE && tinyMCE.get('text')) {
                tinyMCE.get('text').setContent(html); return true; }
            return false; }""", html)
    if not usou_tinymce:
        pagina.fill("#text", html)


def salvar(pagina):
    pagina.click("input[name='form.button.save']")
    pagina.wait_for_load_state("networkidle")
    erros = pagina.locator(".portalMessage.error, dl.portalMessage.error")
    assert erros.count() == 0, "erro ao salvar: %s" % erros.first.inner_text()
    assert "portal_factory" not in pagina.url, "o formulario nao foi salvo"
    # Endereco do objeto pela aba "Visualizar": depois de salvar, o Plone
    # pode mostrar outra pagina (ex.: folder_contents, no caso de pastas)
    visualizar = pagina.locator("#contentview-view a")
    href = visualizar.get_attribute("href") if visualizar.count() else pagina.url
    return href.split("?")[0].rstrip("/").rsplit("/view", 1)[0]


def criar(pagina, pasta, tipo, titulo, descricao="", texto=None, arquivos=None):
    abrir(pagina, "%s/createObject?type_name=%s" % (pasta, tipo.replace(" ", "+")))
    pagina.fill("#title", titulo)
    if descricao:
        pagina.fill("#description", descricao)
    if texto:
        texto_rico(pagina, texto)
    for campo, caminho in (arquivos or {}).items():
        pagina.set_input_files("input[name='%s']" % campo, str(caminho))
    return salvar(pagina)


def publicar(pagina, url, transicao="publish", estado="published"):
    """Aplica a transicao do fluxo de trabalho pelo menu Estado."""
    abrir(pagina, url + "/view")  # /view: a URL de um Arquivo faz o download
    link = pagina.locator("#workflow-transition-%s" % transicao)
    if link.count() == 0:
        return False  # tipo sem essa transicao (ex.: fluxo de um estado)
    abrir(pagina, link.get_attribute("href"))
    assert pagina.locator("#plone-contentmenu-workflow .state-%s" % estado).count() > 0, \
        "o item nao ficou no estado %s" % estado
    return True


def apagar(pagina, url):
    abrir(pagina, url + "/delete_confirmation")
    pagina.click("input[name='form.button.Delete'], input[type=submit].destructive")
    pagina.wait_for_load_state("networkidle")
    return pagina.request.get(url).status == 404
