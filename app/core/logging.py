"""
Fournit un logger standard par composant. Les préfixes visibles dans les logs
([SUPERVISEUR], [EVALUATEUR], [ANALYSTE]...) sont écrits directement dans les
messages par les appelants (voir workflows/*.py), PAS ajoutés ici — un même
logger "SUPERVISEUR" écrit des lignes concernant différents agents au fil
d'un même workflow, donc le préfixe doit rester au niveau du message, pas du
logger lui-même.
"""
from __future__ import annotations

import logging
import sys

_LOGGERS: dict[str, logging.Logger] = {}


def get_logger(name: str) -> logging.Logger:
    if name in _LOGGERS:
        return _LOGGERS[name]

    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)
    logger.propagate = False

    if not logger.handlers:
        handler = logging.StreamHandler(sys.stdout)
        formatter = logging.Formatter("%(asctime)s %(message)s", datefmt="%H:%M:%S")
        handler.setFormatter(formatter)
        logger.addHandler(handler)

    _LOGGERS[name] = logger
    return logger
