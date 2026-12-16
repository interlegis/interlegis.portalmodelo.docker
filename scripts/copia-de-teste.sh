#!/usr/bin/env bash
#
# Sobe uma copia de teste de um portal a partir de um backup, para testar
# upgrade e rollback sem tocar na producao. Veja tests/funcional/README.md.
#
# O backup e um .tar.gz com filestorage/Data.fs e blobstorage/ (como o
# gerado pelo backup dos portais). A copia fica num volume Docker separado
# (pmteste_data) e responde em http://localhost:$PORTA (padrao 18100).
#
# Uso:
#   scripts/copia-de-teste.sh criar <backup.tar.gz> <versao-original>
#       Cria o volume a partir do backup. <versao-original> e a imagem em
#       que o portal estava (ex.: 3.0-21); define os marcadores /data/.upgrade-*
#       como estariam num volume que rodou o configure.sh ate essa versao.
#   scripts/copia-de-teste.sh subir <imagem>
#       Sobe zeoserver e Plone com a imagem (ex.: 3.0-23), sem migrar os
#       dados, e cria o usuario de teste (Manager) na raiz do Zope.
#   scripts/copia-de-teste.sh migrar <imagem>
#       Roda o configure.sh da imagem (servico plonecfg): migra os dados.
#   scripts/copia-de-teste.sh corrigir-miniaturas <imagem>
#       Roda scripts/rollback-fix-scales.py com a imagem e reinicia o Plone.
#   scripts/copia-de-teste.sh sites
#       Lista os sites Plone da copia e suas URLs.
#   scripts/copia-de-teste.sh parar | apagar
#       Para os containers | apaga containers e volume.
#
# Usuario de teste: $USUARIO / $SENHA (padrao teste-funcional / teste-funcional).

set -euo pipefail

cd "$(dirname "$0")/.."
REPO="$PWD"
PROJETO=pmteste
VOLUME=${PROJETO}_data
PORTA=${PORTA:-18100}
USUARIO=${USUARIO:-teste-funcional}
SENHA=${SENHA:-teste-funcional}
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

compose() {
  local img=$1; shift
  cat > "$TMP/compose.yml" <<EOF
name: $PROJETO
services:
  zeoserver:
    image: interlegis/portalmodelo:$img
    platform: linux/amd64
    command: zeoserver
    environment:
      ZEO_SHARED_BLOB_DIR: 'on'
    volumes: [data:/data]
  plone:
    image: interlegis/portalmodelo:$img
    platform: linux/amd64
    environment:
      ZEO_ADDRESS: zeoserver:8100
      ZEO_SHARED_BLOB_DIR: 'on'
    ports: ["$PORTA:8080"]
    depends_on: [zeoserver]
    volumes: [data:/data]
  plonecfg:
    image: interlegis/portalmodelo:$img
    platform: linux/amd64
    entrypoint: /configure.sh
    environment:
      ZEO_ADDRESS: zeoserver:8100
    depends_on: [zeoserver]
    volumes: [data:/data]
volumes:
  data:
    external: true
    name: $VOLUME
EOF
  docker compose -f "$TMP/compose.yml" "$@"
}

# Roda um script Python (bin/instance run) com a imagem, como cliente ZEO
zope_run() {
  local img=$1 script=$2
  docker run --rm --platform linux/amd64 --network ${PROJETO}_default \
    -v "$VOLUME:/data" -v "$script:/tmp/script.py:ro" \
    -e ZEO_ADDRESS=zeoserver:8100 -e ZEO_SHARED_BLOB_DIR=on \
    "interlegis/portalmodelo:$img" run /tmp/script.py 2>&1 | { grep '^PM:' || true; } | sed 's/^PM: //'
}

esperar_zeo() {
  for _ in $(seq 1 60); do
    compose "$1" logs zeoserver 2>/dev/null | grep "listening on" >/dev/null && return 0
    sleep 2
  done
  echo "zeoserver nao subiu" >&2; exit 1
}

esperar_plone() {
  for _ in $(seq 1 120); do
    curl -s -o /dev/null "http://localhost:$PORTA/" && return 0
    sleep 3
  done
  echo "Plone nao respondeu em http://localhost:$PORTA" >&2; exit 1
}

script_sites() {
  cat > "$TMP/sites.py" <<'EOF'
def find_sites(container, depth=0):
    for obj in container.objectValues():
        if obj.meta_type == 'Plone Site':
            yield obj
        elif depth < 3 and obj.meta_type == 'Folder':
            for site in find_sites(obj, depth + 1):
                yield site
for site in find_sites(app):
    mt = site.portal_migration
    print "PM: %s (Plone: dados %s, codigo %s)" % (
        '/'.join(site.getPhysicalPath()), mt.getInstanceVersion(),
        mt.getFileSystemVersion())
EOF
  chmod 644 "$TMP/sites.py"
}

versao_num() { echo "${1#3.0-}"; }

cmd=${1:-}
case "$cmd" in
  criar)
    backup=${2:?informe o backup .tar.gz}; original=${3:?informe a versao original (ex.: 3.0-21)}
    [ -f "$backup" ] || { echo "Backup nao encontrado: $backup" >&2; exit 1; }
    if docker volume inspect "$VOLUME" >/dev/null 2>&1; then
      echo "O volume $VOLUME ja existe. Rode '$0 apagar' antes." >&2; exit 1
    fi
    marcadores=""
    for v in 3.0-12 3.0-17 3.0-18 3.0-20 3.0-22; do
      [ "$(versao_num "$v")" -le "$(versao_num "$original")" ] && marcadores="$marcadores $v"
    done
    docker volume create "$VOLUME" >/dev/null
    docker run --rm -v "$VOLUME:/data" -v "$(cd "$(dirname "$backup")" && pwd):/bk:ro" \
      -e ARQ="$(basename "$backup")" -e MARCADORES="$marcadores" debian bash -c '
      set -e
      tar xzf "/bk/$ARQ" -C /data
      mkdir -p /data/log /data/instance /data/zeoserver
      echo "# copia de teste" > /data/.custom-installed.cfg
      for v in $MARCADORES; do echo "Successfully upgraded Portal to version $v." > /data/.upgrade-$v; done
      chown -R 500:500 /data'
    echo "Volume $VOLUME criado. Marcadores:${marcadores:- nenhum}"
    ;;
  subir)
    img=${2:?informe a imagem (ex.: 3.0-23)}
    compose "$img" up -d zeoserver >/dev/null 2>&1
    esperar_zeo "$img"
    cat > "$TMP/usuario.py" <<EOF
import transaction
acl = app.acl_users
if acl.getUser('$USUARIO') is None:
    acl._doAddUser('$USUARIO', '$SENHA', ['Manager'], [])
    transaction.commit()
    print "PM: usuario de teste criado: $USUARIO"
else:
    print "PM: usuario de teste ja existe: $USUARIO"
EOF
    chmod 644 "$TMP/usuario.py"
    zope_run "$img" "$TMP/usuario.py"
    compose "$img" up -d plone >/dev/null 2>&1
    esperar_plone
    script_sites
    echo "Sites (imagem $img):"
    zope_run "$img" "$TMP/sites.py" | while read -r linha; do
      echo "  http://localhost:$PORTA${linha%% *}  ${linha#* }"
    done
    ;;
  migrar)
    img=${2:?informe a imagem (ex.: 3.0-23)}
    compose "$img" stop plone >/dev/null 2>&1 || true
    compose "$img" up -d zeoserver >/dev/null 2>&1
    esperar_zeo "$img"
    compose "$img" run --rm plonecfg 2>&1 | grep -E "Upgrading Portal|Successfully|Error|ERROR" | grep -v "sc.social.like.install" || true
    ;;
  corrigir-miniaturas)
    img=${2:?informe a imagem (ex.: 3.0-21)}
    docker run --rm --platform linux/amd64 --network ${PROJETO}_default \
      -v "$VOLUME:/data" -v "$REPO/scripts/rollback-fix-scales.py:/tmp/fix.py:ro" \
      -e ZEO_ADDRESS=zeoserver:8100 -e ZEO_SHARED_BLOB_DIR=on \
      "interlegis/portalmodelo:$img" run /tmp/fix.py 2>&1 | { grep -E "miniaturas|Error" || true; }
    compose "$img" restart plone >/dev/null 2>&1
    esperar_plone
    ;;
  sites)
    script_sites
    img=$(docker inspect -f '{{.Config.Image}}' ${PROJETO}-plone-1 2>/dev/null | sed 's/.*://') || true
    [ -n "$img" ] || { echo "A copia nao esta no ar" >&2; exit 1; }
    zope_run "$img" "$TMP/sites.py" | while read -r linha; do
      echo "http://localhost:$PORTA${linha%% *}  ${linha#* }"
    done
    ;;
  parar)
    compose 3.0-23 down >/dev/null 2>&1 || true
    echo "Containers parados; o volume $VOLUME foi mantido."
    ;;
  apagar)
    compose 3.0-23 down >/dev/null 2>&1 || true
    docker volume rm "$VOLUME" >/dev/null 2>&1 || true
    echo "Copia de teste apagada."
    ;;
  *)
    sed -n '2,30p' "$0" | sed 's/^# \{0,1\}//'
    exit 1
    ;;
esac
