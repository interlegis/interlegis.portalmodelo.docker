# -*- coding: utf-8 -*-
#
# Remove dos sites Plone os registros de camadas de navegador (browser
# layers) de pacotes que nao existem mais na imagem.
#
# Use ANTES do upgrade de portais criados com imagens antigas (ex.: 3.0-5),
# que tem produtos instalados cujos pacotes sairam das imagens seguintes,
# como o Products.UserAndGroupSelectionWidget (dependencia do
# collective.xmpp.core). O registro da camada continua no banco e, sem o
# pacote, o upgrade falha ao gravar o registro de componentes do site:
#
#   PicklingError: Can't pickle <class '...interfaces.ICustomFormLayer'>:
#   import of module ... failed
#
# Veja UPGRADE.md. Uso, com a imagem nova no docker-compose.yml e o
# zeoserver no ar, antes de rodar o plonecfg (configure.sh):
#
#   docker-compose run --rm \
#     -v $PWD/scripts/upgrade-fix-missing-layers.py:/tmp/fix.py:ro \
#     plone run /tmp/fix.py
#
# Pode ser executado mais de uma vez. Atua em todos os sites Plone na raiz
# do Zope e em pastas abaixo dela (ex.: /pasta/portal), ate 3 niveis. So
# remove registros de camadas cujo modulo nao pode ser importado.
import transaction
from plone.browserlayer.interfaces import ILocalBrowserLayerType
from ZODB.broken import Broken
from zope.component.hooks import setSite


def find_sites(container, depth=0):
    for obj in container.objectValues():
        if obj.meta_type == 'Plone Site':
            yield obj
        elif depth < 3 and obj.meta_type == 'Folder':
            for site in find_sites(obj, depth + 1):
                yield site


def is_missing(component):
    return isinstance(component, type) and issubclass(component, Broken)


total = 0
for site in list(find_sites(app)):
    setSite(site)
    path = '/'.join(site.getPhysicalPath())
    sm = site.getSiteManager()
    missing = [reg for reg in sm.registeredUtilities()
               if reg.provided is ILocalBrowserLayerType and
               is_missing(reg.component)]
    for reg in missing:
        sm.unregisterUtility(component=reg.component,
                             provided=ILocalBrowserLayerType,
                             name=reg.name)
        print "%s: removida a camada %s (pacote ausente)" % (path, reg.name)
    # unregisterUtility nao tira a classe ausente da lista de subscribers do
    # registro (a comparacao falha com classes "broken"); tira-se aqui.
    utilities = sm.utilities
    by_provided = utilities._subscribers[0] if utilities._subscribers else {}
    subscribers = by_provided.get(ILocalBrowserLayerType, {})
    purged = 0
    for name, values in list(subscribers.items()):
        kept = tuple(v for v in values if not is_missing(v))
        if len(kept) != len(values):
            subscribers[name] = kept
            purged += len(values) - len(kept)
    if purged:
        utilities._p_changed = True
        utilities.changed(utilities)
        print "%s: removida(s) %d entrada(s) de subscribers" % (path, purged)
    transaction.commit()
    if not missing and not purged:
        print "%s: nenhuma camada de pacote ausente" % path
    total += len(missing) + purged
print "Total: %d registro(s) removido(s)" % total
