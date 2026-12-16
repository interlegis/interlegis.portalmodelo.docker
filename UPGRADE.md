# Upgrade de portais para a 3.0-22 ou posterior

A 3.0-22 atualiza o Plone de 4.3.6 para 4.3.19, e a 3.0-23 acrescenta um
hotfix de segurança. O upgrade tem duas partes, que devem ser feitas
**separadas, nesta ordem**:

1. **[Trocar a imagem](#etapa-1-trocar-a-imagem-e-testar-sem-migrar-os-dados)**
   e testar as funcionalidades do portal, **sem migrar os dados**. Nessa
   etapa o banco continua no formato do Plone 4.3.6, e o rollback para a
   versão anterior é simples.
2. **[Migrar os dados](#etapa-2-migrar-os-dados)** (rodar o
   `configure.sh`), só depois de a etapa 1 ser aprovada. A migração não
   pode ser desfeita no lugar: depois dela, voltar à versão anterior exige
   restaurar o backup ou fica limitado (veja o [ROLLBACK.md](ROLLBACK.md)).

## Etapa 1: trocar a imagem e testar, sem migrar os dados

O código da imagem nova vale assim que o Plone reinicia com ela, com ou
sem migração dos dados. Isso inclui o Plone 4.3.19 e os hotfixes de
segurança. Basta trocar a imagem.

* **docker-compose:** troque a tag da imagem dos serviços `plone` e
  `zeoserver` e rode `docker-compose up -d plone zeoserver`. **Não rode o
  serviço `plonecfg`**: é ele que migra os dados.
* **Kubernetes:** troque a imagem dos deployments do Plone e do zeoserver.
  Os pods não rodam o `configure.sh`, então os dados não são migrados.

Confira no log da instância (`/data/log/instance.log`, ou no volume do pod
do Plone) que o hotfix foi aplicado:

```
INFO Products.PloneHotfix20261215 Hotfix installed.
```

### Teste as funcionalidades antes de prosseguir

Esta é a hora de achar problemas: enquanto os dados não forem migrados,
voltar à imagem anterior é simples. Teste o que o portal usa, por exemplo:

* capa, com as tiles do `collective.cover` (carrossel, listas);
* listagens de notícias e eventos, agenda, galerias e páginas com imagens;
* busca;
* formulários (PloneFormGen), ouvidoria, enquetes, newsletter;
* páginas de parlamentares, legislaturas e transparência;
* login, edição e criação de conteúdo, histórico de versões;
* painéis de controle usados pela Casa.

Parte disso é automatizada em [tests/funcional](tests/funcional/README.md):
testes com navegador que criam e publicam conteúdo, enviam imagens e
arquivos, buscam, enviam formulários (PloneFormGen, fale conosco,
ouvidoria), votam em enquete, enviam boletim, montam galerias e conferem a
capa e as seções. Rode-os numa cópia do
portal (`scripts/copia-de-teste.sh`) antes e depois da troca de imagem e
compare os resultados. Eles não substituem olhar as páginas específicas da
Casa.

Nos testes feitos, um portal sem migração se comportou como na versão
anterior. As exceções foram painéis de configuração de add-ons com upgrade
pendente: o do `sc.social.like`, por exemplo, deu erro num portal vindo da
3.0-5.

Enquanto os dados não forem migrados:

* o painel de controle avisa que "a configuração do site precisa ser
  atualizada". **Não clique para atualizar** pelo painel: isso migraria os
  dados sem o preparo da etapa 2;
* não instale nem reinstale produtos pelo painel. Num portal vindo de
  imagem antiga isso pode falhar
  ([veja a etapa 2](#3-portais-criados-com-imagens-antigas-remova-camadas-de-pacotes-ausentes))
  e, se funcionar, grava dados do código novo no banco.

### Se algo não funcionar: voltar à imagem anterior

Volte a imagem para a versão anterior e siga o
[procedimento sem backup do ROLLBACK.md](ROLLBACK.md#opção-2-voltar-sem-backup).
Ele inclui o script `scripts/rollback-fix-scales.py`, para as miniaturas
de imagem geradas pela imagem nova, e o reinício do Plone. Isso foi
testado de volta até a 3.0-5, com um portal que rodou na 3.0-23 sem
migração: o portal voltou a se comportar como antes.

## Etapa 2: migrar os dados

Só depois de a etapa 1 ser aprovada.

### 1. Faça backup do `/data`

Com os containers parados, inclua os arquivos ocultos. Veja os comandos no
[ROLLBACK.md](ROLLBACK.md#opção-1-restaurar-o-backup-recomendada). Depois
da migração, o backup é o único jeito garantido de voltar ao estado
anterior.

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

* **Crie o `/data/.custom-installed.cfg` antes da migração**, com
  qualquer conteúdo. Sem ele, a configuração inicial roda sobre um portal
  que já existe. Pelo que está em `configure.cfg` e `cfg_portal.py`, ela
  cria um site `portal` na raiz do Zope, se não houver um, e altera a
  senha do usuário `admin` da raiz. Esse caminho não foi testado.
* Não crie os marcadores `.upgrade-*` das versões que o portal nunca
  usou. Os upgrades dessas versões precisam rodar. Foi testado a partir da
  3.0-5, com todos os upgrades rodando em sequência.

### 3. Portais criados com imagens antigas: remova camadas de pacotes ausentes

Portais criados com imagens antigas (por exemplo, a 3.0-5) podem ter
produtos instalados cujos pacotes saíram das imagens seguintes, como o
`Products.UserAndGroupSelectionWidget`. O registro da camada de navegador
desses produtos continua no banco, e a migração falha com:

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

### 4. Migre

```
docker-compose up -d zeoserver
docker-compose run --rm plonecfg
docker-compose up -d plone
```

A saída do `plonecfg` deve terminar com
`Successfully upgraded Portal to version 3.0-22.` O aviso
`Step sc.social.like.install has an invalid import handler` é inofensivo:
é um registro antigo no `portal_setup`.

Depois, repita os testes da etapa 1. O aviso de que "a configuração do
site precisa ser atualizada" deve ter sumido do painel de controle.
