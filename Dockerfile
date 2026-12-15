# syntax=docker/dockerfile:1
FROM plone:4.3.19

LABEL maintainer="Fabio Rauber <fabiorauber@gmail.com>"

USER root
WORKDIR /plone/instance

# ---------------------------------------------------------------------------
# 1) Pacotes de sistema de runtime (raramente muda)
# ---------------------------------------------------------------------------
# Debian stretch saiu dos espelhos oficiais: usar archive.debian.org.
# docker-clean e removido para que o cache de .deb (cache mount) funcione.
COPY vendor/*.deb /tmp/debs/
RUN --mount=type=cache,target=/var/cache/apt,sharing=locked \
    --mount=type=cache,target=/var/lib/apt/lists,sharing=locked \
    printf '%s\n' \
      'deb http://archive.debian.org/debian stretch main' \
      'deb http://archive.debian.org/debian-security stretch/updates main' \
      > /etc/apt/sources.list && \
    printf '%s\n' 'Acquire::Check-Valid-Until "false";' 'Acquire::Retries "5";' \
      > /etc/apt/apt.conf.d/99archive && \
    rm -f /etc/apt/apt.conf.d/docker-clean && \
    apt-get update && \
    apt-get install -y --no-install-recommends \
      libxml2 libxslt1.1 libjpeg62-turbo zlib1g libbz2-1.0 libssl1.1 \
      libldap-2.4-2 libsasl2-2 libmariadbclient18 libreadline7 \
      libsnappy1v5 libmagic1 \
      readline-common xpdf xsltproc poppler-utils wv unzip lynx links elinks && \
    dpkg -i /tmp/debs/*.deb && \
    rm -rf /tmp/debs

COPY sitecustomize.py /usr/local/lib/python2.7/site-packages/
# Pre-compila como root: o precompiler do buildout (rodando como plone)
# tentaria gravar o .pyc em um diretorio do root
RUN python -m py_compile /usr/local/lib/python2.7/site-packages/sitecustomize.py

# ---------------------------------------------------------------------------
# 2) Buildout: so e refeito quando mudam os arquivos de buildout/versoes
# ---------------------------------------------------------------------------
COPY --chown=plone:plone site.cfg legacy-versions.cfg portalmodelo-versions.cfg /plone/instance/

# O buildout roda SEM acesso a rede (install-from-cache), usando apenas os
# pacotes de vendor/dist/, montados so durante este passo (nao entram na
# imagem). Se faltar algum pacote, rode scripts/update-vendor.sh (ver README).
#
# As dependencias de compilacao sao instaladas e removidas na mesma camada.
# Os eggs compilados ficam num cache do BuildKit (/eggs-cache) e sao
# restaurados a cada build, evitando recompilar lxml & cia quando so a
# configuracao muda. Para um build totalmente limpo: docker builder prune.
RUN --mount=type=cache,target=/var/cache/apt,sharing=locked \
    --mount=type=cache,target=/var/lib/apt/lists,sharing=locked \
    --mount=type=cache,target=/eggs-cache,uid=500,gid=500 \
    --mount=type=bind,source=vendor/dist,target=/plone/vendor/dist \
    buildDeps="build-essential libssl-dev libjpeg62-turbo-dev libldap2-dev libsasl2-dev libbz2-dev libreadline-dev libxml2-dev libxslt1-dev default-libmysqlclient-dev libsnappy-dev libmagic-dev zlib1g-dev" && \
    apt-get update && \
    apt-get install -y --no-install-recommends $buildDeps && \
    gosu plone cp -an /eggs-cache/. /plone/buildout-cache/eggs/ && \
    { gosu plone buildout -c site.cfg \
        buildout:download-cache=/plone/vendor buildout:install-from-cache=true || \
      { echo "ERRO: buildout falhou. Se faltou algum pacote (\"Couldn't find a distribution\"), rode scripts/update-vendor.sh e faca commit de vendor/dist/ (ver README)." >&2; exit 1; }; } && \
    gosu plone cp -an /plone/buildout-cache/eggs/. /eggs-cache/ && \
    apt-get purge -y --auto-remove $buildDeps && \
    rm -rf /tmp/*

# ---------------------------------------------------------------------------
# 3) Scripts e configuracoes usados apenas em tempo de execucao
# ---------------------------------------------------------------------------
COPY --chown=plone:plone cfg_portal.py configure.cfg upgrades.cfg warmup.ini /plone/instance/
COPY --chmod=755 docker-entrypoint.sh configure.sh /

# O healthcheck da imagem oficial testa so a porta 8080 (Zope ou bin/zeo);
# o zeoserver do Portal Modelo escuta na 8100
HEALTHCHECK --interval=1m --timeout=5s --start-period=1m \
  CMD nc -z -w5 127.0.0.1 8080 || nc -z -w5 127.0.0.1 8100 || exit 1

# UID/GID numericos (plone = 500): permite runAsNonRoot no Kubernetes
USER 500:500
