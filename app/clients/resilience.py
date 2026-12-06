"""
Wrapper générique retry/timeout/escalade — appelé par tous les workflows
pour CHAQUE appel à un agent (voir workflows/*.py, `appeler_avec_resilience`).

- Retry jusqu'à settings.MAX_RETRIES fois (avec un léger backoff) sur
  AgentError, AgentTimeoutError, ou toute exception inattendue.
- Applique un timeout "réel" via asyncio.wait_for : utile le jour où les
  agents mockés seront remplacés par de vrais appels réseau (les mocks
  simulent déjà un timeout via ModePanne.TIMEOUT, mais un vrai agent qui ne
  répond jamais doit être coupé ici, pas seulement par le mock).
- Si TOUS les essais échouent : marque state.agent_en_panne, ajoute une
  entrée dans state.erreurs, logue, puis relève AgentIndisponibleError.
  Chaque workflow l'attrape via son `except Exception:` générique et bascule
  en escalade_humaine (WF-Résilience) — voir workflows/diagnostic.py etc.,
  fonction `_echec_technique`.
"""
from __future__ import annotations

import asyncio
from typing import Awaitable, Callable, Optional, TypeVar

from app.agents.base import AgentError, AgentTimeoutError
from app.core.config import settings
from app.core.logging import get_logger
from app.schemas.shared_state import SharedState

T = TypeVar("T")

logger = get_logger("RESILIENCE")


class AgentIndisponibleError(Exception):
    """Levée quand un agent a épuisé tous ses essais — signal pour le
    workflow appelant de basculer en escalade_humaine."""

    def __init__(self, agent: str, tentatives: int):
        self.agent = agent
        self.tentatives = tentatives
        super().__init__(f"[{agent}] indisponible après {tentatives} tentative(s)")


async def appeler_avec_resilience(
    nom_agent: str,
    coro_factory: Callable[[], Awaitable[T]],
    state: SharedState,
    max_retries: Optional[int] = None,
) -> T:
    """
    coro_factory : fonction SANS argument qui renvoie la coroutine à exécuter,
    ex. `lambda: evaluateur.lancer_diagnostic(request)`. Un lambda est
    nécessaire (pas directement la coroutine) car une coroutine déjà démarrée
    ne peut pas être relancée à la tentative suivante.
    """
    tentatives_max = max_retries if max_retries is not None else settings.MAX_RETRIES
    derniere_erreur: Optional[BaseException] = None

    for tentative in range(1, tentatives_max + 2):  # 1 essai initial + N retries
        try:
            resultat = await asyncio.wait_for(coro_factory(), timeout=settings.TIMEOUT_SECONDS)
            if tentative > 1:
                logger.info(f"[{nom_agent.upper()}] réussi après {tentative} tentative(s)")
            return resultat

        except (AgentTimeoutError, asyncio.TimeoutError) as exc:
            derniere_erreur = exc
            logger.info(f"[{nom_agent.upper()}] timeout (tentative {tentative}/{tentatives_max + 1})")
        except AgentError as exc:
            derniere_erreur = exc
            logger.info(f"[{nom_agent.upper()}] erreur (tentative {tentative}/{tentatives_max + 1}) : {exc}")
        except Exception as exc:  # filet de sécurité : même politique de retry pour l'imprévu
            derniere_erreur = exc
            logger.info(
                f"[{nom_agent.upper()}] échec inattendu (tentative {tentative}/{tentatives_max + 1}) : {exc}"
            )

        state.retry_count += 1
        if tentative <= tentatives_max:
            await asyncio.sleep(settings.DELAI_RETRY_SECONDS)

    state.agent_en_panne = nom_agent
    state.erreurs.append(
        f"{nom_agent} indisponible après {tentatives_max + 1} tentative(s) : {derniere_erreur}"
    )
    logger.info(f"[{nom_agent.upper()}] marqué en panne — workflow_id={state.workflow_id}")

    raise AgentIndisponibleError(nom_agent, tentatives_max + 1)
