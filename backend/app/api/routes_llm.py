from __future__ import annotations

from fastapi import APIRouter

from backend.app.api.llm import adventure_spine as _adventure_spine
from backend.app.api.llm import player_safe as _player_safe
from backend.app.api.llm import prep_draft as _prep_draft
from backend.app.api.llm import proposals as _proposals
from backend.app.api.llm import provider as _provider
from backend.app.api.llm import scribe as _scribe
from backend.app.api.llm import session_prep as _session_prep
from backend.app.api.llm.adventure_spine import *
from backend.app.api.llm.player_safe import *
from backend.app.api.llm.prep_draft import *
from backend.app.api.llm.proposals import *
from backend.app.api.llm.provider import *
from backend.app.api.llm.scribe import *
from backend.app.api.llm.schemas import *
from backend.app.api.llm.session_prep import *
from backend.app.api.llm.shared import *


router = APIRouter()
for _subrouter in (
    _provider.router,
    _scribe.router,
    _player_safe.router,
    _proposals.router,
    _adventure_spine.router,
    _prep_draft.router,
    _session_prep.router,
):
    router.include_router(_subrouter)


_AGGREGATOR_INTERNALS = {
    "_adventure_spine",
    "_player_safe",
    "_prep_draft",
    "_proposals",
    "_provider",
    "_scribe",
    "_session_prep",
    "_subrouter",
}
__all__ = [
    name
    for name in globals()
    if not name.startswith("__") and name not in _AGGREGATOR_INTERNALS
]
