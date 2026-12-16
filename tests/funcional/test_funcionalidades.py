# -*- coding: utf-8 -*-
"""Formularios e funcionalidades dos produtos do Portal Modelo.

Sao as partes que mais dependem de add-ons e, por isso, as que mais podem
quebrar numa troca de imagem: formularios (PloneFormGen), fale conosco,
ouvidoria, enquetes, boletins (EasyNewsletter), galeria de fotos e a
edicao da capa (collective.cover).

Varios testes enviam e-mail: so rodam com o Mailpit da copia de teste
(scripts/copia-de-teste.sh), que recebe todos os e-mails do portal.
O conteudo e criado numa pasta de teste, apagada no fim; a solicitacao de
teste da ouvidoria tambem e apagada.
"""
import pytest

from utilitarios import abrir, apagar, criar, png, publicar, salvar, texto_rico

EMAIL_VISITANTE = "visitante-teste@example.com"


def enviar(pagina, botao):
    pagina.click(botao)
    pagina.wait_for_load_state("networkidle")
    erros = pagina.locator("#content .field.error, #content .error .fieldErrorBox")
    textos = [t.strip() for t in erros.all_inner_texts() if t.strip()]
    assert not textos, "o formulario recusou o envio: %s" % textos


def captcha(pagina):
    """Preenche a resposta do reCAPTCHA, se o formulario tiver um.

    A copia de teste usa as chaves de teste do Google, com as quais qualquer
    resposta e aceita (o script do Google e bloqueado pelos testes).
    """
    pagina.evaluate("""() => {
        const widget = document.querySelector('.g-recaptcha');
        if (!widget) return;
        const campo = document.createElement('textarea');
        campo.name = 'g-recaptcha-response';
        campo.value = 'teste-funcional';
        campo.style.display = 'none';
        widget.closest('form').appendChild(campo);
    }""")


@pytest.fixture(scope="module")
def pasta(editor, portal, estado):
    url = criar(editor, portal, "Folder", "Teste funcionalidades %s" % estado["sufixo"],
                "Pasta criada pelos testes funcionais; pode ser apagada.")
    publicar(editor, url)
    yield url
    apagar(editor, url)


@pytest.fixture(scope="module")
def token(estado):
    """Texto unico desta execucao, para achar os e-mails enviados."""
    return "teste%s" % estado["sufixo"].replace("-", "")


def test_formulario_ploneformgen(editor, visitante, pasta, token, emails, tela):
    """Cria um formulario (campos e envio por e-mail padrao), visitante envia."""
    url = criar(editor, pasta, "FormFolder", "Formulário de teste")
    publicar(editor, url)
    abrir(visitante, url)
    visitante.fill("#replyto", EMAIL_VISITANTE)
    visitante.fill("#topic", "Formulário %s" % token)
    visitante.fill("#comments", "Mensagem enviada pelo teste funcional.")
    enviar(visitante, "input[name=form_submit]")
    assert visitante.locator("#content >> text=Formulário %s" % token).count() > 0, \
        "a página de agradecimento não mostra os dados enviados"
    tela(visitante, "formulario-enviado")
    assert emails.esperar("Formulário %s" % token), "o e-mail do formulário não chegou"


def test_fale_conosco(visitante, portal, token, emails):
    abrir(visitante, portal + "/contact-info")
    visitante.fill("#sender_fullname", "Visitante de Teste")
    visitante.fill("#sender_from_address", EMAIL_VISITANTE)
    visitante.fill("#subject", "Fale conosco %s" % token)
    visitante.fill("#message", "Mensagem enviada pelo teste funcional.")
    captcha(visitante)
    enviar(visitante, "input[name='form.button.Send']")
    assert visitante.locator(".portalMessage.error, dl.portalMessage.error").count() == 0
    assert emails.esperar("Fale conosco %s" % token), "o e-mail do fale conosco não chegou"


def test_ouvidoria(editor, visitante, portal, token, emails, tela):
    """Visitante abre uma solicitacao na ouvidoria e a consulta pelo protocolo."""
    ouvidoria = portal + "/ouvidoria"
    if visitante.request.get(ouvidoria + "/++add++Claim").status != 200:
        pytest.skip("o portal não tem a ouvidoria em /ouvidoria")
    abrir(visitante, ouvidoria + "/++add++Claim")
    visitante.fill("#form-widgets-title", "Ouvidoria %s" % token)
    visitante.fill("#form-widgets-description", "Solicitação enviada pelo teste funcional.")
    visitante.fill("#form-widgets-name", "Visitante de Teste")
    visitante.fill("#form-widgets-cpf", "52998224725")  # CPF de exemplo, valido
    visitante.fill("#form-widgets-email", EMAIL_VISITANTE)
    captcha(visitante)
    enviar(visitante, "#form-buttons-save")
    solicitacao = visitante.url.split("?")[0].rstrip("/")
    try:
        assert "++add++" not in solicitacao, "a solicitação não foi criada"
        protocolo = solicitacao.rsplit("/", 1)[1]
        assert visitante.locator("#content >> text=%s" % protocolo).count() > 0, \
            "a solicitação não mostra o protocolo"
        tela(visitante, "ouvidoria-solicitacao")
        assert emails.esperar("Ouvidoria %s" % token, para=EMAIL_VISITANTE), \
            "o e-mail para quem abriu a solicitação não chegou"
        # Consulta pelo protocolo, como o cidadao faz depois
        abrir(visitante, "%s/@@search-claim?claim=%s" % (ouvidoria, protocolo))
        assert visitante.locator("#content >> text=Ouvidoria %s" % token).count() > 0, \
            "a consulta pelo protocolo não acha a solicitação"
    finally:
        if "++add++" not in solicitacao:
            apagar(editor, solicitacao)


def test_enquete(editor, visitante, pasta, tela):
    abrir(editor, pasta + "/++add++collective.polls.poll")
    editor.fill("#form-widgets-IBasic-title", "Enquete de teste")
    editor.check("#form-widgets-allow_anonymous-0")
    editor.check("#form-widgets-show_results-0")
    # As opcoes sao editadas por um widget em JavaScript sobre esta textarea
    editor.evaluate("document.querySelector('#form-widgets-options').value = 'Sim\\nNão'")
    enviar(editor, "#form-buttons-save")
    url = salvar_url(editor)
    assert publicar(editor, url, "open", "open"), "a enquete não tem a transição abrir"
    abrir(visitante, url)
    visitante.locator("#content input[name=options]").first.check()
    enviar(visitante, "input[name='poll.submit']")
    assert visitante.locator("#content >> text=Total de votos: 1").count() > 0, \
        "o voto não foi contado"
    tela(visitante, "enquete-votada")


def test_boletim(editor, pasta, token, emails):
    """Cria um boletim com um assinante, escreve uma edicao e a envia."""
    abrir(editor, pasta + "/createObject?type_name=EasyNewsletter")
    editor.fill("#title", "Boletim de teste")
    editor.fill("#senderEmail", "boletim-teste@example.com")
    editor.fill("#senderName", "Boletim de teste")
    editor.fill("#testEmail", "boletim-teste@example.com")
    boletim = salvar(editor)
    abrir(editor, boletim + "/createObject?type_name=ENLSubscriber")
    editor.fill("#fullname", "Assinante de Teste")
    editor.fill("#email", EMAIL_VISITANTE)
    salvar(editor)
    abrir(editor, boletim + "/createObject?type_name=ENLIssue")
    editor.fill("#title", "Boletim %s" % token)
    texto_rico(editor, "<p>Edição enviada pelo teste funcional.</p>")
    edicao = salvar(editor)
    abrir(editor, edicao + "/send-issue-form")
    editor.check("#confirm_send")
    enviar(editor, "#form_send")
    assert emails.esperar("Boletim %s" % token, para=EMAIL_VISITANTE), \
        "a edição do boletim não chegou ao assinante"


@pytest.mark.parametrize("visao", ["galleryview", "galleria_view"])
def test_galeria_de_fotos(editor, visitante, pasta, tmp_path, tela, visao):
    """Pasta com fotos exibida como galeria (plonetruegallery e galleria)."""
    galeria = criar(editor, pasta, "Folder", "Galeria %s" % visao)
    publicar(editor, galeria)
    for n in (1, 2):
        imagem = tmp_path / ("foto-%d.png" % n)
        imagem.write_bytes(png(320 + n * 40, 240))
        criar(editor, galeria, "Image", "Foto %d" % n, arquivos={"image_file": imagem})
    abrir(editor, "%s/selectViewTemplate?templateId=%s" % (galeria, visao))
    abrir(visitante, galeria)
    visitante.wait_for_timeout(2000)  # galerias montadas por JavaScript
    imagens = visitante.evaluate("""() => [...document.querySelectorAll('#content img')]
        .filter(i => /\/foto-\d/.test(i.src)).map(i => i.complete && i.naturalWidth > 0)""")
    assert imagens and all(imagens), "a galeria não mostra as fotos: %s" % imagens
    tela(visitante, "galeria-" + visao)


def test_editar_capa(editor, portal, tela):
    """Abre a edicao da capa (collective.cover) sem salvar nada."""
    abrir(editor, portal)
    if "portaltype-collective-cover-content" not in (editor.get_attribute("body", "class") or ""):
        pytest.skip("a capa do portal não é uma capa do collective.cover")
    capa = editor.locator("#contentview-edit a").get_attribute("href").rsplit("/edit", 1)[0]
    abrir(editor, capa + "/compose")
    tiles = editor.locator("#content .tile").count()
    assert tiles > 0, "a edição da capa não mostra os tiles"
    tela(editor, "capa-compor")
    abrir(editor, capa + "/layoutedit")
    assert editor.locator("#content .cover-row, #content .layout").count() > 0, \
        "o editor de layout da capa não carregou"


def salvar_url(pagina):
    """URL do item exibido, sem /view (formularios z3c.form do Dexterity)."""
    return pagina.url.split("?")[0].rstrip("/").rsplit("/view", 1)[0]
