# Upgrade de portais para a 3.0-22 ou posterior

A 3.0-22 atualiza o Plone de 4.3.6 para 4.3.19. Na primeira execução do
`configure.sh` (serviço `plonecfg` do `docker-compose.yml`), o banco é
migrado e todos os upgrade steps pendentes dos add-ons são aplicados. O
`configure.sh` também roda os upgrades das versões anteriores (3.0-12,
3.0-17, 3.0-18 e 3.0-20) que ainda não foram aplicados.

Para voltar atrás depois do upgrade, veja o [ROLLBACK.md](ROLLBACK.md).

## Antes do upgrade

### 1. Faça backup do `/data`

Com os containers parados, inclua os arquivos ocultos. Veja os comandos no
[ROLLBACK.md](ROLLBACK.md#opção-1-restaurar-o-backup-recomendada).

### 2. Confira os marcadores em `/data`

O `configure.sh` decide o que rodar pelos arquivos abaixo:

| Arquivo | Se não existir, o `configure.sh`... |
|---|---|
| `/data/.custom-installed.cfg` | roda a configuração inicial (`configure.cfg`) |
| `/data/.upgrade-3.0-12`, `-17`, `-18`, `-20` | roda os upgrades dessas versões |
| `/data/.upgrade-3.0-22` | migra o Plone para o 4.3.19 |

Portais que nunca rodaram o `configure.sh` não têm nenhum desses
arquivos. É o caso, por exemplo, de portais em Kubernetes, cujos pods não
rodam o `configure.sh`. Nesse caso:

* **Crie o `/data/.custom-installed.cfg` antes do upgrade**, com qualquer
  conteúdo. Sem ele, a configuração inicial roda sobre um portal que já
  existe. Pelo que está em `configure.cfg` e `cfg_portal.py`, ela cria um
  site `portal` na raiz do Zope, se não houver um, e altera a senha do
  usuário `admin` da raiz. Esse caminho não foi testado.
* Não crie os marcadores `.upgrade-*` das versões que o portal nunca
  usou. Os upgrades dessas versões precisam rodar. Foi testado a partir da
  3.0-5, com todos os upgrades rodando em sequência.

### 3. Portais criados com imagens antigas: remova camadas de pacotes ausentes

Portais criados com imagens antigas (por exemplo, a 3.0-5) podem ter
produtos instalados cujos pacotes saíram das imagens seguintes, como o
`Products.UserAndGroupSelectionWidget`. O registro da camada de navegador
desses produtos continua no banco, e o upgrade falha com:

```
PicklingError: Can't pickle <class 'Products.UserAndGroupSelectionWidget.interfaces.ICustomFormLayer'>:
import of module Products.UserAndGroupSelectionWidget.interfaces failed
```

Nesse caso, nenhum upgrade é aplicado (a não ser o da 3.0-20, que só mexe
no tema) e o `plonecfg` termina com erro. Para evitar isso, rode antes do
`plonecfg` o script
[`scripts/upgrade-fix-missing-layers.py`](scripts/upgrade-fix-missing-layers.py),
com a imagem nova e o zeoserver no ar:

```
docker-compose up -d zeoserver
docker-compose run --rm \
  -v $PWD/scripts/upgrade-fix-missing-layers.py:/tmp/fix.py:ro \
  plone run /tmp/fix.py
```

O script só remove registros de camadas cujo pacote não existe na imagem.
Ele pode ser rodado em qualquer portal e mais de uma vez; quando não há
nada a remover, informa `nenhuma camada de pacote ausente`.

## Upgrade

```
docker-compose up -d zeoserver
docker-compose run --rm plonecfg
docker-compose up -d plone
```

A saída do `plonecfg` deve terminar com
`Successfully upgraded Portal to version 3.0-22.` O aviso
`Step sc.social.like.install has an invalid import handler` é inofensivo:
é um registro antigo no `portal_setup`.

Depois, confira a capa, a listagem de notícias, páginas com imagens e o
painel de controle.
