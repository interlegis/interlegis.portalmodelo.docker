# -*- coding: utf-8 -*-
#
# Remove as miniaturas de imagem gravadas no banco (anotacao "plone.scale").
# O Plone as recria sob demanda, na primeira vez que cada uma e exibida.
#
# Use apos um rollback da imagem 3.0-22 ou posterior (Plone 4.3.19) para a
# 3.0-21 ou anterior (Plone 4.3.6) sem restaurar backup. Veja ROLLBACK.md.
# As miniaturas geradas pelo Plone 4.3.19 usam a classe
# plone.scale.storage.ScalesDict, que o codigo do Plone 4.3.6 nao conhece. Sem esta limpeza, as listagens de noticias e videos
# (agregador/summary_view) dao erro 500, o carrossel da capa
# (collective.cover) some e as URLs @@images/... dao 404
# ("AttributeError: get" no log).
#
# Uso, ja com a imagem 3.0-21 no docker-compose.yml e o zeoserver no ar:
#
#   docker-compose run --rm \
#     -v $PWD/scripts/rollback-fix-scales.py:/tmp/fix.py:ro \
#     plone run /tmp/fix.py
#   docker-compose restart plone
#
# Reinicie o Plone depois (ou rode o script com ele parado): o cache em
# memoria do plone.app.caching pode guardar paginas com links para as
# miniaturas apagadas, que dao 404 ate o reinicio. Se houver um proxy de
# cache (Varnish etc.) na frente do portal, limpe-o tambem.
#
# No Kubernetes, copie o script para o pod do Plone (kubectl cp) e rode
# "bin/instance run /tmp/fix.py" nele; depois, "kubectl rollout restart"
# no deployment do Plone.
#
# Pode ser executado mais de uma vez. Atua em todos os sites Plone na raiz
# do Zope e em pastas abaixo dela (ex.: /pasta/portal), ate 3 niveis.
import transaction
from zope.annotation.interfaces import IAnnotations
from zope.component.hooks import setSite


def find_sites(container, depth=0):
    for obj in container.objectValues():
        if obj.meta_type == 'Plone Site':
            yield obj
        elif depth < 3 and obj.meta_type == 'Folder':
            for site in find_sites(obj, depth + 1):
                yield site


total = 0
for site in list(find_sites(app)):
    setSite(site)
    count = 0
    for brain in site.portal_catalog.unrestrictedSearchResults():
        try:
            annotations = IAnnotations(brain._unrestrictedGetObject(), None)
        except Exception:
            continue
        # Apagar a chave nao carrega o objeto quebrado
        if annotations is not None and 'plone.scale' in annotations:
            del annotations['plone.scale']
            count += 1
    transaction.commit()
    print "%s: miniaturas removidas de %d objetos" % (
        '/'.join(site.getPhysicalPath()), count)
    total += count
print "Total: miniaturas removidas de %d objetos" % total
