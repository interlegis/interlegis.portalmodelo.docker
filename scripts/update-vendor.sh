#!/usr/bin/env bash
#
# Atualiza vendor/dist/ com todos os pacotes Python que o buildout precisa
# alem dos que ja vem na imagem oficial plone:4.3.19.
#
# O build da imagem (Dockerfile) roda o buildout sem acesso a rede, usando
# apenas vendor/dist/. Rode este script sempre que mudar alguma versao ou
# pacote em site.cfg, legacy-versions.cfg ou portalmodelo-versions.cfg, e
# faca commit do resultado em vendor/dist/.
#
# O script roda o buildout com acesso a rede (PyPI e dist.plone.org), num
# container limpo da imagem base, e copia para vendor/dist/ exatamente os
# arquivos que o buildout usou. Arquivos que deixaram de ser usados sao
# removidos. Pacotes que so existem em vendor/dist/ (ex.: hachoir-*, que
# sairam do PyPI) continuam disponiveis para o buildout via find-links.
#
# Requer Docker. Uso: scripts/update-vendor.sh

set -euo pipefail

cd "$(dirname "$0")/.."
REPO="$PWD"
# Dentro do repositorio, para funcionar com Docker Desktop/Rancher Desktop,
# que so compartilham algumas pastas do host com a VM
OUT="$REPO/vendor/.dist-new"
rm -rf "$OUT"
mkdir -p "$OUT"
trap 'rm -rf "$OUT"' EXIT

# Mesmas dependencias de compilacao do Dockerfile (manter em sincronia)
BUILD_DEPS="build-essential libssl-dev libjpeg62-turbo-dev libldap2-dev libsasl2-dev libbz2-dev libreadline-dev libxml2-dev libxslt1-dev default-libmysqlclient-dev libsnappy-dev libmagic-dev zlib1g-dev"

docker run --rm --platform linux/amd64 --user root \
  -e BUILD_DEPS="$BUILD_DEPS" \
  -v "$REPO:/src:ro" \
  -v "$OUT:/out" \
  --entrypoint bash \
  plone:4.3.19 -c '
set -e
printf "%s\n" \
  "deb http://archive.debian.org/debian stretch main" \
  "deb http://archive.debian.org/debian-security stretch/updates main" \
  > /etc/apt/sources.list
printf "%s\n" "Acquire::Check-Valid-Until \"false\";" "Acquire::Retries \"5\";" \
  > /etc/apt/apt.conf.d/99archive
echo "Instalando dependencias de compilacao..."
apt-get update -qq
apt-get install -y -qq --no-install-recommends $BUILD_DEPS > /dev/null

cd /plone/instance
cp /src/site.cfg /src/legacy-versions.cfg /src/portalmodelo-versions.cfg .
mkdir -p vendor/dist
cp /src/vendor/dist/* vendor/dist/
mkdir -p /out/dist
chown -R plone:plone /plone/instance /out

# O buildout nao repete downloads que falham; como e idempotente, basta
# roda-lo de novo
for attempt in 1 2 3 4 5; do
  gosu plone buildout -c site.cfg buildout:download-cache=/out && break
  [ "$attempt" -eq 5 ] && { echo "buildout falhou apos 5 tentativas" >&2; exit 1; }
  echo "buildout falhou (tentativa $attempt/5), repetindo em $((attempt * 15))s..." >&2
  sleep $((attempt * 15))
done
'

if [ -z "$(ls -A "$OUT/dist")" ]; then
  echo "Nenhum pacote baixado; vendor/dist/ nao foi alterado." >&2
  exit 1
fi

rm -rf vendor/dist
mv "$OUT/dist" vendor/dist

echo
echo "vendor/dist/ atualizado: $(ls vendor/dist | wc -l | tr -d ' ') arquivos, $(du -sh vendor/dist | cut -f1)."
echo "Alteracoes (revise e faca commit):"
git status --short -- vendor/dist | sed 's/^/  /'
