"""Session AI identity is chosen once, independently of later profile edits.

Snapshots contain configuration and environment variable names, never credentials.
Call inside the caller's transaction so rejected preflight requests roll back any
legacy first-use choice together with the rest of their writes.
"""
from __future__ import annotations

import json
from uuid import UUID

from sqlalchemy import update
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import set_committed_value

from backend.app.api.errors import api_error
from backend.app.db.models import LlmProviderProfile, Scene, Session as CampaignSession
from backend.app.time import utc_now_z


def bind_session_provider(db: Session, session: CampaignSession, profile_id: UUID | str, *, expected_profile_updated_at: str | None = None) -> LlmProviderProfile:
    requested_id = str(profile_id)
    if session.ai_provider_json is None:
        profile = db.get(LlmProviderProfile, requested_id)
        if profile is None:
            raise api_error(404, "llm_provider_not_found", "LLM provider profile not found")
        if expected_profile_updated_at is not None and profile.updated_at != expected_profile_updated_at:
            raise api_error(409, "llm_provider_changed", "The provider profile changed after your review. Review and test the current settings before choosing it for this session.")
        snapshot = {
            "provider_profile_id": profile.id,
            "label": profile.label,
            "vendor": profile.vendor,
            "base_url": profile.base_url,
            "model_id": profile.model_id,
            "transport": profile.transport or "chat_completions",
            "key_source": {"type": profile.key_source_type, "ref": profile.key_source_ref},
            "conformance_level": profile.conformance_level,
            "capabilities": json.loads(profile.capabilities_json or "{}"),
            "generation_params": json.loads(profile.generation_params_json or "{}"),
            "bound_at": utc_now_z(),
            "profile_updated_at": profile.updated_at,
        }
        encoded = json.dumps(snapshot, ensure_ascii=False, sort_keys=True)
        try:
            changed = db.execute(update(CampaignSession).where(
                CampaignSession.id == session.id,
                CampaignSession.ai_provider_json.is_(None),
            ).values(ai_provider_json=encoded).execution_options(synchronize_session=False))
        except OperationalError as error:
            if "locked" in str(error).lower():
                raise api_error(409, "session_ai_provider_busy", "Another request is choosing this session's AI provider; retry") from error
            raise
        if changed.rowcount == 0:
            db.refresh(session)
        else:
            set_committed_value(session, "ai_provider_json", encoded)
    try:
        bound = json.loads(session.ai_provider_json or "null")
    except (ValueError, TypeError) as error:
        raise api_error(409, "session_ai_provider_invalid", "The saved session AI configuration is invalid") from error
    if not isinstance(bound, dict) or not bound.get("provider_profile_id"):
        raise api_error(409, "session_ai_provider_invalid", "The saved session AI configuration is invalid")
    if bound["provider_profile_id"] != requested_id:
        raise api_error(409, "session_ai_provider_locked", "This session already has a fixed AI provider and model. Choose another session to use a different configuration.")
    # A detached profile is intentional: generation and repairs must use the
    # immutable identity even if the original row was edited after selection.
    key_source = bound["key_source"]
    return LlmProviderProfile(
        id=bound["provider_profile_id"], label=bound["label"], vendor=bound["vendor"],
        base_url=bound["base_url"], model_id=bound["model_id"],
        transport=bound.get("transport", "chat_completions"),
        key_source_type=key_source["type"], key_source_ref=key_source.get("ref"),
        conformance_level=bound["conformance_level"],
        capabilities_json=json.dumps(bound.get("capabilities", {}), ensure_ascii=False, sort_keys=True),
        generation_params_json=json.dumps(bound.get("generation_params", {}), ensure_ascii=False, sort_keys=True),
        last_probe_result_json=None, probed_at=None,
        created_at=bound["bound_at"], updated_at=bound["bound_at"],
    )


def session_provider(db: Session, profile_id: UUID | str, *, campaign_id: UUID | str, session_id: UUID | str | None, scene_id: UUID | str | None = None) -> LlmProviderProfile:
    if scene_id is not None:
        scene = db.get(Scene, str(scene_id))
        if scene is None:
            raise api_error(404, "scene_not_found", "Scene not found")
        if scene.campaign_id != str(campaign_id):
            raise api_error(400, "scene_campaign_mismatch", "Scene does not belong to campaign")
        if session_id is not None and scene.session_id is not None and scene.session_id != str(session_id):
            raise api_error(400, "scene_session_mismatch", "Scene does not belong to session")
        session_id = session_id or scene.session_id
    if session_id is None:
        profile = db.get(LlmProviderProfile, str(profile_id))
        if profile is None:
            raise api_error(404, "llm_provider_not_found", "LLM provider profile not found")
        return profile
    session = db.get(CampaignSession, str(session_id))
    if session is None:
        raise api_error(404, "session_not_found", "Session not found")
    if session.campaign_id != str(campaign_id):
        raise api_error(400, "session_campaign_mismatch", "Session does not belong to campaign")
    return bind_session_provider(db, session, profile_id)
