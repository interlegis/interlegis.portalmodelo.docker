# interlegis.portalmodelo.docker

[![Build Status](https://drone.interlegis.leg.br/api/badges/SPDT/interlegis.portalmodelo.docker/status.svg)](https://drone.interlegis.leg.br/SPDT/interlegis.portalmodelo.docker)

Containers docker para o Portal Modelo

## Requirements

### Docker

Para usar esta imagem você precisa ter o Docker daemon instalado. Verifique a documentação em https://docs.docker.com/install/

Instalação do Docker

No terminal digite o comando abaixo para se tornar usuário root:
```  
  sudo -s
```

Para instalar o Docker em sua máquina, rode o comando:

```
  curl -ssl https://get.docker.com | sh
```

Verifique se o Docker foi devidamente instalado, digitando o seguinte domando no terminal.
```
  docker ps
```
O retorno do comando acima, caso o Docker esteja devidamente instalado será algo como:
```
CONTAINER ID        IMAGE               COMMAND             CREATED         STATUS              PORTS               NAMES
```


### Docker-compose

O Docker-compose é desejável (rode como root): 

```
curl -L https://github.com/docker/compose/releases/download/1.25.5/docker-compose-`uname -s`-`uname -m` > /usr/local/bin/docker-compose

chmod +x /usr/local/bin/docker-compose
```

## Exemplo de Docker-compose

Salve o seguinte trecho como  docker-compose.yml no diretório de sua preferência. Preencha as variáveis no container plonecfg, para a configuração inicial do Portal Modelo: 

```
version: '3'
services:
  plone:
    image: interlegis/portalmodelo:3.0-22
    restart: always
    environment:
      ZEO_ADDRESS: zeoserver:8100
      ZEO_SHARED_BLOB_DIR: 'on'
    ports:
      - 8080:8080
      - 8881:8881
    depends_on:
     - zeoserver
    volumes:
     - data:/data

  zeoserver:
    image: interlegis/portalmodelo:3.0-22
    restart: always
    command: zeoserver
    environment:
      ZEO_SHARED_BLOB_DIR: 'on'
    volumes:
      - data:/data

  plonecfg:
    image: interlegis/portalmodelo:3.0-22
    environment:
      ZEO_ADDRESS: zeoserver:8100
      EMAIL: "contato@tecnico.leg.br"
      PASSWORD: "adminpw"
      TITLE: "Câmara Municipal"
      DESCR: "Teste - DF"
      HOSTNAME: "teste.df.leg.br"
    entrypoint: "/configure.sh"
    depends_on:
     - zeoserver
    volumes:
      - data:/data

volumes:
  data:
    driver: local

```

## Construindo a imagem

A imagem é baseada na imagem oficial `plone:4.3.19` e requer o BuildKit
(padrão nas versões atuais do Docker):

```
docker build --platform linux/amd64 -t interlegis/portalmodelo:3.0-22 .
```

Observações:

* `legacy-versions.cfg` fixa as versões de todos os pacotes usados na imagem
  3.0-21 (Plone 4.3.6); os pins do Plone 4.3.19 e do
  `portalmodelo-versions.cfg` têm precedência sobre ele.
* `vendor/` contém dependências que não estão mais disponíveis nos
  repositórios públicos (eggs `hachoir-*`, removidos do PyPI, e os pacotes
  Debian `xlhtml`/`ppthtml`).
* Inclui os hotfixes de segurança publicados após o Plone 4.3.19
  (`Products.PloneHotfix20200121`, `Products.PloneHotfix20210518` e
  `Products.isurlinportal` 1.2.1), os últimos disponíveis para a série 4.3.
* Os eggs compilados ficam em um cache do BuildKit e são reaproveitados entre
  builds. Para um build totalmente limpo, rode `docker builder prune` antes.

## Executando

```
cd <diretorio do docker-compose.yml>
docker-compose up -d
```

## O que está acontecendo?

Para visualizar os logs na tela:

```
docker-compose logs -f
```

## Contribuindo

Aceitamos Pull Requests e Issues!
