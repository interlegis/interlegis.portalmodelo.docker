# -*- coding: utf-8 -*-
"""Tarefas do dia a dia de quem publica conteudo, pelo navegador.

Todo o conteudo e criado dentro de uma pasta de teste, apagada no ultimo
teste. Os testes rodam em ordem e dependem da pasta criada no primeiro.
"""
import struct
import zlib

import pytest


# --- utilitarios ------------------------------------------------------------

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


def publicar(pagina, url):
    abrir(pagina, url + "/view")  # /view: a URL de um Arquivo faz o download
    transicao = pagina.locator("#workflow-transition-publish")
    if transicao.count() == 0:
        return False  # tipo sem transicao "publicar" (ex.: fluxo de um estado)
    abrir(pagina, transicao.get_attribute("href"))
    assert pagina.locator("#plone-contentmenu-workflow .state-published").count() > 0, \
        "o item nao ficou publicado"
    return True


@pytest.fixture(scope="module")
def arquivos(tmp_path_factory):
    pasta = tmp_path_factory.mktemp("upload")
    imagem = pasta / "imagem-teste.png"
    imagem.write_bytes(png())
    pdf = pasta / "documento-teste.pdf"
    pdf.write_bytes(PDF)
    return {"imagem": imagem, "pdf": pdf}


@pytest.fixture
def pasta(estado):
    if "pasta" not in estado:
        pytest.skip("a pasta de teste nao foi criada")
    return estado["pasta"]


# --- testes -----------------------------------------------------------------

def test_login(editor, portal):
    abrir(editor, portal)
    assert editor.locator("a[href$='/logout']").count() > 0, "o login falhou"


def test_criar_e_publicar_pasta(editor, portal, estado):
    url = criar(editor, portal, "Folder", "Teste funcional %s" % estado["sufixo"],
                "Pasta criada pelos testes funcionais; pode ser apagada.")
    estado["pasta"] = url
    publicar(editor, url)


def test_noticia_com_imagem(editor, visitante, pasta, estado, arquivos, tela):
    termo = "noticiateste%s" % estado["sufixo"].replace("-", "")
    url = criar(editor, pasta, "News Item", "Notícia de teste %s" % termo,
                "Descrição da notícia de teste.",
                "<p>Texto da notícia com <strong>negrito</strong>.</p>",
                {"image_file": arquivos["imagem"]})
    estado["noticia"], estado["termo"] = url, termo
    assert editor.locator("text=negrito").count() > 0, "o texto nao aparece"
    assert publicar(editor, url), "notícia sem transição de publicar"
    # Visitante ve a noticia publicada e a miniatura da imagem
    abrir(visitante, url)
    assert visitante.locator("text=negrito").count() > 0
    imagem = visitante.request.get(url + "/@@images/image/thumb")
    assert imagem.status == 200 and imagem.headers["content-type"].startswith("image/")
    tela(visitante, "noticia-publicada")


def test_pagina_editar_e_historico(editor, pasta, estado):
    url = criar(editor, pasta, "Document", "Página de teste %s" % estado["sufixo"],
                texto="<p>Primeira versão.</p>")
    abrir(editor, url + "/edit")
    texto_rico(editor, "<p>Segunda versão do texto.</p>")
    editor.fill("#cmfeditions_version_comment", "edição do teste funcional")
    salvar(editor)
    assert editor.locator("text=Segunda versão do texto").count() > 0
    abrir(editor, url + "/@@historyview")
    assert editor.locator("text=edição do teste funcional").count() > 0, \
        "a nova versão não aparece no histórico"


def test_evento(editor, pasta, estado):
    url = criar(editor, pasta, "Event", "Evento de teste %s" % estado["sufixo"],
                texto="<p>Descrição do evento.</p>")
    assert editor.locator("text=Descrição do evento").count() > 0
    publicar(editor, url)


def test_arquivo(editor, visitante, pasta, estado, arquivos):
    url = criar(editor, pasta, "File", "Arquivo de teste %s" % estado["sufixo"],
                arquivos={"file_file": arquivos["pdf"]})
    publicar(editor, url)
    download = visitante.request.get(url + "/at_download/file")
    assert download.status == 200
    assert download.body().startswith(b"%PDF"), "o download não é o PDF enviado"


def test_imagem(editor, visitante, pasta, estado, arquivos):
    url = criar(editor, pasta, "Image", "Imagem de teste %s" % estado["sufixo"],
                arquivos={"image_file": arquivos["imagem"]})
    publicar(editor, url)
    for escala in ("thumb", "preview", "mini"):
        resposta = visitante.request.get("%s/@@images/image/%s" % (url, escala))
        assert resposta.status == 200, "miniatura %s respondeu %s" % (escala, resposta.status)


def test_listagem_da_pasta(visitante, pasta, tela):
    abrir(visitante, pasta)
    for titulo in ("Notícia de teste", "Evento de teste", "Arquivo de teste"):
        assert visitante.locator("text=%s" % titulo).count() > 0, \
            "%s não aparece na listagem da pasta" % titulo
    tela(visitante, "pasta-de-teste")


def test_busca(visitante, portal, estado):
    if "termo" not in estado:
        pytest.skip("a notícia não foi criada")
    abrir(visitante, "%s/@@search?SearchableText=%s" % (portal, estado["termo"]))
    assert visitante.locator("text=Notícia de teste").count() > 0, \
        "a notícia não aparece na busca"


def test_salvar_painel_de_controle(editor, portal):
    """Salva o painel de configuração do site sem alterar nada."""
    abrir(editor, portal + "/@@site-controlpanel")
    editor.click("input[name='form.actions.save']")
    editor.wait_for_load_state("networkidle")
    assert editor.locator(".portalMessage.error, dl.portalMessage.error").count() == 0


def test_apagar_pasta(editor, pasta, estado):
    abrir(editor, pasta + "/delete_confirmation")
    editor.click("input[name='form.button.Delete'], input[type=submit].destructive")
    editor.wait_for_load_state("networkidle")
    resposta = editor.request.get(pasta)
    assert resposta.status == 404, "a pasta de teste não foi apagada"
    del estado["pasta"]
