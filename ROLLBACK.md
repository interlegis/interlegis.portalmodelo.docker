# Rollback de versão do Portal Modelo

Este documento explica como voltar um portal para uma imagem anterior, caso
uma atualização quebre alguma funcionalidade.

## Qual é o caso?

| De | Dados migrados? | Para | Procedimento |
|---|---|---|---|
| 3.0-23 | — | 3.0-22 | [Só trocar a imagem](#entre-versões-com-o-mesmo-plone) |
| 3.0-22 ou posterior (Plone 4.3.19) | **não** (etapa 1 do [UPGRADE.md](UPGRADE.md)) | a versão original do portal, qualquer que seja | [Voltar sem backup](#opção-2-voltar-sem-backup) |
| 3.0-22 ou posterior | sim | 3.0-17 a 3.0-21 (Plone 4.3.6) | [Restaurar o backup](#opção-1-restaurar-o-backup-recomendada) ou [voltar sem backup](#opção-2-voltar-sem-backup) |
| 3.0-22 ou posterior | sim, num portal que veio de versão anterior à 3.0-17 | a versão original do portal | Só [restaurando o backup](#opção-1-restaurar-o-backup-recomendada). Sem backup, [volte para a 3.0-21](#portais-que-vieram-de-versões-anteriores-à-30-17) |

O jeito de manter o rollback simples é seguir o [UPGRADE.md](UPGRADE.md):
trocar a imagem e **testar as funcionalidades antes de migrar os dados**.
Enquanto os dados não forem migrados, dá para voltar a qualquer versão
anterior sem backup.

Os dados foram migrados se existir o arquivo `/data/.upgrade-3.0-22`, ou
se o painel de controle **não** mostrar o aviso de que "a configuração do
site precisa ser atualizada".

## Entre versões com o mesmo Plone

As imagens 3.0-22 e 3.0-23 usam o mesmo Plone 4.3.19 e o mesmo banco. A
3.0-23 só acrescenta um hotfix de segurança, que não grava nada no banco.
Basta trocar a tag da imagem e reiniciar os containers. Não é preciso mexer
nos dados.

## Voltar do Plone 4.3.19 para o 4.3.6

Na primeira execução do `configure.sh` da 3.0-22 ou posterior, o banco é
migrado do Plone 4.3.6 para o 4.3.19, junto com os upgrade steps pendentes
dos add-ons. O Plone não tem downgrade: o código antigo passa a ler um
banco já migrado.

Se os dados **não** foram migrados (o portal só rodou com a imagem nova),
use a [opção 2](#opção-2-voltar-sem-backup), com a versão original do
portal como destino. Nos testes, a única coisa que a imagem nova gravou e
o código antigo não lê foram as miniaturas de imagem, que o script da
opção 2 remove.

### Opção 1: restaurar o backup (recomendada)

É o único caminho que devolve o portal exatamente ao estado anterior. A
desvantagem é perder o que foi editado no portal entre o upgrade e o
rollback.

Para que esta opção exista, faça o backup do volume `/data` **antes** do
upgrade, com os containers parados. O backup precisa incluir os arquivos
ocultos `/data/.upgrade-*`, `/data/.custom-installed.cfg` e
`/data/.upgrades-installed.cfg`.

```
docker-compose stop plone zeoserver
docker run --rm -v <projeto>_data:/data -v $PWD:/backup debian \
  tar czf /backup/data-antes-do-upgrade.tgz -C /data .
```

Para restaurar:

```
docker-compose down
docker run --rm -v <projeto>_data:/data -v $PWD:/backup debian \
  sh -c 'rm -rf /data/* /data/.[!.]* && tar xzf /backup/data-antes-do-upgrade.tgz -C /data'
# volte a tag da imagem no docker-compose.yml para a versão anterior
docker-compose up -d plone zeoserver
```

Se o backup tiver só `filestorage` e `blobstorage`, crie também as pastas
`/data/instance` e `/data/zeoserver` (dono `500:500`), que as imagens até a
3.0-21 esperam encontrar. Recrie também os marcadores `/data/.upgrade-*`
das versões já aplicadas e o `/data/.custom-installed.cfg`. Sem eles, o
`configure.sh` roda de novo a configuração inicial e os upgrades antigos.

### Opção 2: voltar sem backup

Foi testado com um portal novo e com cópias de portais em produção:

* **dados não migrados:** de 3.0-23 de volta para a 3.0-5;
* **dados migrados:** de 3.0-23 para a 3.0-21 e para a 3.0-17. Com dados
  migrados, não vale para voltar a versões anteriores à 3.0-17: veja
  [a seção sobre esses portais](#portais-que-vieram-de-versões-anteriores-à-30-17).

**O problema.** As miniaturas de imagem geradas pelo Plone 4.3.19 são
gravadas com uma classe (`plone.scale.storage.ScalesDict`) que o código do
Plone 4.3.6 não conhece. Nos casos cobertos por esta opção, essa foi a
única incompatibilidade no banco. Se só a imagem for trocada:

* as listagens de notícias e vídeos (`agregador/summary_view`) e as páginas
  de parlamentares com foto dão erro 500;
* as tiles do `collective.cover` na capa (carrossel, lista) quebram. Em
  alguns portais a capa inteira é substituída pelo HTML de exemplo do tema,
  com links para páginas que não existem;
* no log aparece `AttributeError: get`.

O resto funciona: navegação, edição, criação de conteúdo, versões, busca e
painéis de controle.

**A correção.** O script
[`scripts/rollback-fix-scales.py`](scripts/rollback-fix-scales.py) apaga
as miniaturas gravadas, e o Plone as recria sob demanda. O script procura
sites Plone na raiz do Zope e em pastas abaixo dela, pode ser executado
mais de uma vez e não altera o conteúdo.

#### Com docker-compose

1. Troque a tag da imagem para a versão anterior em todos os serviços do
   `docker-compose.yml` (`plone`, `zeoserver` e `plonecfg`).
2. Suba o zeoserver com a imagem antiga:
   ```
   docker-compose up -d zeoserver
   ```
3. Rode o script com a imagem antiga:
   ```
   docker-compose run --rm \
     -v $PWD/scripts/rollback-fix-scales.py:/tmp/fix.py:ro \
     plone run /tmp/fix.py
   ```
   A saída informa quantos objetos foram limpos em cada site, por exemplo
   `/pasta/portal: miniaturas removidas de 101 objetos`.
4. Suba (ou reinicie) o Plone:
   ```
   docker-compose up -d plone
   docker-compose restart plone
   ```
   O reinício é obrigatório se o Plone estava no ar durante o passo 3: o
   cache em memória pode guardar páginas com links para as miniaturas
   apagadas, que dão 404 até o reinício.
5. Se houver um proxy de cache (Varnish etc.) na frente do portal, limpe-o.

#### No Kubernetes

1. Troque a imagem dos deployments do Plone e do zeoserver para a versão
   anterior e espere os pods subirem.
2. Copie o script para o pod do Plone e rode-o com a instância desse pod:
   ```
   kubectl cp scripts/rollback-fix-scales.py <pod-do-plone>:/tmp/fix.py -n <namespace>
   kubectl exec <pod-do-plone> -n <namespace> -- bin/instance run /tmp/fix.py
   ```
3. Reinicie o Plone:
   ```
   kubectl rollout restart deploy <deployment-do-plone> -n <namespace>
   ```
4. Limpe o proxy de cache, se houver.

Esta variante não foi testada num cluster. O script é o mesmo, rodando como
mais um cliente ZEO, que é o que os testes com docker-compose verificaram.

#### Portais que vieram de versões anteriores à 3.0-17

Vale só quando os dados já foram migrados. Num portal que estava numa
imagem antiga (por exemplo, a 3.0-5), a migração para a 3.0-22 ou
posterior também aplica upgrade steps de add-ons
que mudam a forma de guardar a configuração. Um exemplo é o
`sc.social.like`, que passa a usar o `portal_registry` e apaga a folha
`sc_social_likes_properties` do `portal_properties`. O código antigo
desses add-ons não funciona com os dados migrados. Num teste de rollback
da 3.0-23 para a 3.0-5 sem backup, todas as páginas do portal, inclusive
as administrativas, deram erro 500
(`AttributeError: sc_social_likes_properties`).

Para esses portais:

* para voltar à versão original, só restaurando o backup;
* sem backup, volte para a **3.0-21**, que também usa o Plone 4.3.6, mas
  tem os add-ons nas versões que o upgrade aplicou. Siga o procedimento
  acima, com a 3.0-21 no lugar da versão anterior. Testado a partir de um
  portal que veio da 3.0-5: depois do script e do reinício, as páginas e
  os painéis se comportaram como na 3.0-23.

#### Depois do rollback

Confira:

* a capa, com as tiles do `collective.cover`;
* a listagem de notícias;
* uma página com imagens;
* que o log não tem mais `AttributeError: get`.

O conteúdo criado ou editado na imagem nova e depois do rollback é
mantido. Versões, histórico e diff continuam funcionando.

Se os dados **não** tinham sido migrados, o portal volta ao estado normal
da versão anterior, sem aviso de upgrade no painel.

Se os dados **tinham** sido migrados, saiba também que:

* **O painel do Plone vai avisar que o site precisa de upgrade.** O banco
  está na versão 4321 e o código na 4310. Não rode o upgrade
  (`@@plone-upgrade`) nem upgrades de produtos pelo painel enquanto o
  portal estiver na versão antiga.
* **O marcador `/data/.upgrade-3.0-22` continua no volume.** Ao voltar
  depois para a 3.0-22 ou posterior, a migração não roda de novo, porque o
  banco já está migrado. Esse retorno não foi coberto pelos testes de
  rollback.
