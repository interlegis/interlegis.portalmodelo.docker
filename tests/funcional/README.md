# Testes funcionais

Testes com navegador (Playwright + pytest) do que os usuários fazem no
portal: entrar, criar e publicar conteúdo, enviar imagens e arquivos,
editar, buscar, salvar o painel de controle e ver a capa e as seções como
visitante. Use antes e depois de trocar a imagem (veja
[UPGRADE.md](../../UPGRADE.md)), sempre numa **cópia** do portal, nunca
em produção: os testes criam conteúdo (uma pasta `teste-funcional-...`,
apagada no fim) e salvam o painel de controle.

## Instalar

```sh
python3 -m venv .venv
.venv/bin/pip install -r tests/funcional/requirements.txt
.venv/bin/playwright install chromium
```

## Subir uma cópia do portal

Com um backup (`.tar.gz` com `filestorage/` e `blobstorage/`) e a imagem em
que o portal está hoje:

```sh
scripts/copia-de-teste.sh criar backup.tar.gz 3.0-21
scripts/copia-de-teste.sh subir 3.0-21     # versão atual, para comparar
```

O script cria o usuário `teste-funcional` (senha `teste-funcional`, papel
Manager) e mostra a URL do site, ex.: `http://localhost:18100/pasta/portal`.

## Rodar

```sh
.venv/bin/pytest tests/funcional --portal http://localhost:18100/pasta/portal
```

Opções: `--usuario`/`--senha` (ou `PM_USUARIO`/`PM_SENHA`), `--resultados
<pasta>` e `--mostrar` (abre o navegador na tela). Leva cerca de 1 minuto.

Os resultados ficam em `tests/funcional/resultados/<data-hora>/`:

- `telas/`: screenshots de cada página testada;
- `metricas.txt`: por página, quantos tiles da capa, imagens, imagens
  quebradas e links;
- `erros-js.txt`: erros de JavaScript e respostas HTTP >= 400 do portal.
  Não fazem os testes falharem, porque os portais costumam ter alguns
  (ex.: imagens apagadas); compare com o resultado da versão anterior.

Requisições a outros servidores (redes sociais, vídeos) são bloqueadas.

## Roteiro de upgrade

```sh
scripts/copia-de-teste.sh subir 3.0-21     # 1. versão atual
.venv/bin/pytest tests/funcional --portal ... --resultados tests/funcional/resultados/antes
scripts/copia-de-teste.sh subir 3.0-23     # 2. nova imagem, sem migrar
.venv/bin/pytest tests/funcional --portal ... --resultados tests/funcional/resultados/sem-migrar
scripts/copia-de-teste.sh migrar 3.0-23    # 3. migra os dados
scripts/copia-de-teste.sh subir 3.0-23
.venv/bin/pytest tests/funcional --portal ... --resultados tests/funcional/resultados/migrado
diff tests/funcional/resultados/{antes,migrado}/metricas.txt
```

Para testar o rollback, suba a imagem antiga sobre os dados já usados pela
nova (`subir 3.0-21`), rode os testes, e depois `corrigir-miniaturas 3.0-21`
(veja [ROLLBACK.md](../../ROLLBACK.md)). Sem a correção, `test_capa` falha
porque a capa perde os tiles.

No fim, `scripts/copia-de-teste.sh apagar` remove a cópia.
