#!/usr/bin/env python3
from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import sys
from pathlib import Path
from typing import Any

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
_VENV_PYTHON = _PROJECT_ROOT / ".venv/bin/python"
_VENV_ROOT = (_PROJECT_ROOT / ".venv").resolve()
if os.environ.get("_MYROLL_VENV_REEXEC") != "1" and _VENV_PYTHON.exists() and Path(sys.prefix).resolve() != _VENV_ROOT:
    os.environ["_MYROLL_VENV_REEXEC"] = "1"
    os.execv(str(_VENV_PYTHON), [str(_VENV_PYTHON), *sys.argv])
sys.path.insert(0, str(_PROJECT_ROOT))

from fastapi.testclient import TestClient

from backend.app.db.engine import reset_engine_cache
from backend.app.db.migrate import upgrade_head
from backend.app.factory import create_app
from backend.app.settings import Settings


DEFAULT_MODEL = "Qwen3.6-35B-A3B-Uncensored-HauhauCS-Aggressive-Q8_K_P"
BLOCKING_FLAGS = {
    "body_over_card_cap",
    "empty_body",
    "no_headings",
    "unclosed_fence",
    "suspicious_fence_span",
    "parser_failure",
    "invalid_utf8",
    "dirty_html",
}


def project_root() -> Path:
    return _PROJECT_ROOT


def _json_response(response) -> dict[str, Any]:  # noqa: ANN001
    try:
        return response.json()
    except Exception:  # noqa: BLE001
        return {"body": response.text[:1000]}


def _assert_run_root(root: Path, repo: Path) -> None:
    resolved = root.resolve()
    artifacts = (repo / "artifacts").resolve()
    if artifacts not in (resolved, *resolved.parents):
        raise SystemExit(f"Run root must be under {artifacts}: {resolved}")


def _post_or_fail(client: TestClient, report: dict[str, Any], key: str, url: str, *, json_body: dict[str, Any]) -> dict[str, Any]:
    response = client.post(url, json=json_body)
    report[f"{key}_status"] = response.status_code
    body = _json_response(response)
    if response.status_code not in {200, 201}:
        report[f"{key}_error"] = body
        raise RuntimeError(f"{key} failed with status {response.status_code}")
    return body


def _write_report(run_root: Path, report: dict[str, Any]) -> None:
    run_root.mkdir(parents=True, exist_ok=True)
    (run_root / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    lines = [
        "# Adventure Spine Real LLM Smoke",
        "",
        f"- Provider: `{report.get('base_url')}`",
        f"- Model: `{report.get('model')}`",
        f"- Fixture: `{report.get('fixture')}`",
        f"- Sections imported: `{report.get('imported_sections')}`",
        f"- Sections reviewed: `{report.get('reviewed_sections')}`",
        f"- Sections selected: `{report.get('selected_section_count')}`",
        f"- Provider probe: `{report.get('provider_probe', {}).get('conformance_level')}`",
        f"- Section summaries: `{report.get('section_summary_counts')}`",
        f"- Rollup groups: `{report.get('rollup_groups_counts')}`",
        f"- Module spine: `{report.get('module_spine_counts')}`",
        f"- Dependency suggestions: `{report.get('dependency_counts')}`",
        f"- Dependency scopes: `{report.get('dependency_scope_statuses')}`",
        f"- Rollup raw-source marker payload count: `{report.get('rollup_raw_source_marker_payload_count')}`",
        f"- Dependency raw-source marker payload count: `{report.get('dependency_raw_source_marker_payload_count')}`",
        f"- Prep packet: `{report.get('prep_packet_hash')}`",
        f"- Adventure prep draft: `{report.get('prep_draft_latest_status')}`",
        f"- Saved prep snapshots: `{report.get('saved_prep_count')}`",
        f"- Merged prep packet: `{report.get('merged_prep_packet_hash')}`",
        f"- Session prep draft: `{report.get('session_prep_draft_latest_status')}`",
        f"- Saved session prep snapshots: `{report.get('saved_session_prep_count')}`",
        "",
    ]
    if report.get("failures"):
        lines.append("## Failures")
        for failure in report["failures"]:
            lines.append(f"- `{failure}`")
        lines.append("")
    if report.get("product_quality_warnings"):
        lines.append("## Product Quality Warnings")
        for warning in report["product_quality_warnings"]:
            lines.append(f"- `{warning}`")
        lines.append("")
    (run_root / "report.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    repo = project_root()
    run_root = Path(os.environ.get("MYROLL_E2E_RUN_ROOT", repo / "artifacts/e2e/adventure-spine-real")).expanduser()
    _assert_run_root(run_root, repo)
    if os.environ.get("MYROLL_E2E_KEEP_RUN_ROOT") != "1" and run_root.exists():
        shutil.rmtree(run_root)
    data_dir = run_root / "data"
    fixture = Path(
        os.environ.get(
            "MYROLL_E2E_ADVENTURE_FIXTURE",
            repo / "backend/tests/fixtures/adventures/gully_golden_gorgon/original.md",
        )
    ).expanduser()
    base_url = os.environ.get("MYROLL_E2E_LLM_BASE_URL", "http://192.168.1.117:1234/v1")
    model = os.environ.get("MYROLL_E2E_LLM_MODEL", DEFAULT_MODEL)
    section_limit_raw = os.environ.get("MYROLL_E2E_ADVENTURE_SECTION_LIMIT", "8").strip().lower()
    section_limit = None if section_limit_raw in {"all", "0", ""} else max(1, int(section_limit_raw))
    dependency_scope_limit_raw = os.environ.get("MYROLL_E2E_ADVENTURE_DEPENDENCY_SCOPE_LIMIT", "2").strip().lower()
    dependency_scope_limit = None if dependency_scope_limit_raw in {"all", "0", ""} else max(1, int(dependency_scope_limit_raw))

    report: dict[str, Any] = {
        "base_url": base_url,
        "model": model,
        "fixture": str(fixture),
        "run_root": str(run_root),
        "failures": [],
        "product_quality_warnings": [],
    }
    try:
        if not fixture.is_file():
            raise RuntimeError(f"Fixture not found: {fixture}")
        for key, value in {
            "MYROLL_DATA_DIR": str(data_dir),
            "MYROLL_DB_PATH": str(data_dir / "myroll.e2e.sqlite3"),
            "MYROLL_ASSET_DIR": str(data_dir / "assets"),
            "MYROLL_BACKUP_DIR": str(data_dir / "backups"),
            "MYROLL_EXPORT_DIR": str(data_dir / "exports"),
            "MYROLL_SEED_MODE": "none",
            "MYROLL_HOST": "127.0.0.1",
            "MYROLL_PORT": "8000",
            "MYROLL_LLM_PAYLOAD_RETENTION": "debug",
        }.items():
            os.environ[key] = value

        reset_engine_cache()
        settings = Settings.from_env()
        upgrade_head(settings)
        client = TestClient(create_app(settings), base_url="http://127.0.0.1:8000")

        campaign = client.post("/api/campaigns", json={"name": "Adventure Spine Real LLM Smoke"}).json()
        report["campaign_id"] = campaign["id"]

        imported = client.post(
            f"/api/campaigns/{campaign['id']}/adventure-sources/import-upload",
            data={
                "title": "Gully of the Golden Gorgon - real provider smoke",
                "license_name": "CC BY 4.0",
                "license_url": "https://creativecommons.org/licenses/by/4.0/",
                "attribution_text": "Gully of the Golden Gorgon by Robert Raulus; text-only test fixture.",
            },
            files={"file": (fixture.name, fixture.read_bytes(), "text/markdown")},
        )
        report["import_status"] = imported.status_code
        if imported.status_code != 201:
            report["import_error"] = _json_response(imported)
            raise RuntimeError("adventure import failed")
        source_detail = imported.json()
        source = source_detail["source"]
        sections = source_detail["sections"]
        report["source_id"] = source["id"]
        report["imported_sections"] = len(sections)

        reviewed = []
        blocked = []
        for section in sections:
            flags = set(section.get("extraction_flags", []))
            if flags & BLOCKING_FLAGS:
                blocked.append({"section_id": section["id"], "heading": section["heading"], "flags": sorted(flags)})
                continue
            response = client.patch(
                f"/api/campaigns/{campaign['id']}/adventure-sections/{section['id']}",
                json={"review_status": "reviewed"},
            )
            if response.status_code == 200:
                reviewed.append(response.json())
            else:
                blocked.append({"section_id": section["id"], "heading": section["heading"], "status": response.status_code})
        selected = reviewed if section_limit is None else reviewed[:section_limit]
        report["reviewed_sections"] = len(reviewed)
        report["blocked_sections"] = blocked
        report["selected_section_count"] = len(selected)
        if not selected:
            raise RuntimeError("no reviewed non-blocking sections selected")

        established = client.patch(
            f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}",
            json={"lifecycle_status": "established"},
        )
        report["establish_status"] = established.status_code
        if established.status_code != 200:
            report["establish_error"] = _json_response(established)
            raise RuntimeError("source establish failed")

        provider = client.post(
            "/api/llm/provider-profiles",
            json={"label": "Adventure Spine real smoke", "vendor": "custom", "base_url": base_url, "model_id": model, "key_source": {"type": "none"}},
        )
        report["provider_create_status"] = provider.status_code
        if provider.status_code != 201:
            report["provider_create_error"] = _json_response(provider)
            raise RuntimeError("provider create failed")
        provider_id = provider.json()["id"]
        report["provider_id"] = provider_id

        probe = client.post(f"/api/llm/provider-profiles/{provider_id}/test")
        report["provider_probe_status"] = probe.status_code
        report["provider_probe"] = _json_response(probe)
        if probe.status_code != 200 or not report["provider_probe"].get("ok"):
            raise RuntimeError("provider structured JSON probe failed")

        section_body = _post_or_fail(
            client,
            report,
            "section_summary",
            f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/spine/section-summaries",
            json_body={"provider_profile_id": provider_id, "section_ids": [item["id"] for item in selected], "confirm_provider_send": True},
        )
        report["section_summary_counts"] = {key: len(section_body.get(key, [])) for key in ("generated", "failed", "skipped")}
        report["section_summary_failed"] = section_body.get("failed", [])
        if not section_body.get("generated") or section_body.get("failed"):
            raise RuntimeError("section summary generation did not fully pass")

        group_body = _post_or_fail(
            client,
            report,
            "rollup_groups",
            f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/spine/rollup-groups",
            json_body={"provider_profile_id": provider_id, "confirm_provider_send": True},
        )
        report["rollup_groups_counts"] = {key: len(group_body.get(key, [])) for key in ("generated", "failed", "skipped")}
        report["rollup_groups_failed"] = group_body.get("failed", [])
        if not group_body.get("generated") or group_body.get("failed"):
            raise RuntimeError("rollup group generation did not fully pass")

        module_body = _post_or_fail(
            client,
            report,
            "module_spine",
            f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/spine/module-spine",
            json_body={"provider_profile_id": provider_id, "confirm_provider_send": False},
        )
        report["module_spine_counts"] = {key: len(module_body.get(key, [])) for key in ("generated", "failed", "skipped")}
        report["module_spine_failed"] = module_body.get("failed", [])
        if not module_body.get("generated") or module_body.get("failed"):
            raise RuntimeError("module spine generation did not fully pass")

        dependencies_before = client.get(
            f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/dependencies",
            params={"provider_profile_id": provider_id},
        )
        report["dependencies_before_status"] = dependencies_before.status_code
        if dependencies_before.status_code != 200:
            report["dependencies_before_error"] = _json_response(dependencies_before)
            raise RuntimeError("dependency status fetch failed")
        dependency_statuses = dependencies_before.json().get("scope_statuses", [])
        ready_dependency_scopes = [
            item["generation_scope_key"]
            for item in dependency_statuses
            if item.get("status") != "blocked" and item.get("scope_type") == "group"
        ]
        if dependency_scope_limit is not None:
            ready_dependency_scopes = ready_dependency_scopes[:dependency_scope_limit]
        report["dependency_scope_statuses_before"] = dependency_statuses
        report["selected_dependency_scopes"] = ready_dependency_scopes
        if not ready_dependency_scopes:
            raise RuntimeError("no ready dependency generation scopes")

        dependency_body = _post_or_fail(
            client,
            report,
            "dependency_suggestions",
            f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/dependencies/suggestions",
            json_body={"provider_profile_id": provider_id, "scope_keys": ready_dependency_scopes, "confirm_provider_send": True},
        )
        report["dependency_counts"] = {key: len(dependency_body.get(key, [])) for key in ("generated", "updated", "linked_prior", "failed", "skipped")}
        report["dependency_failed"] = dependency_body.get("failed", [])
        report["dependency_scope_statuses"] = dependency_body.get("scope_statuses", [])
        if dependency_body.get("failed"):
            warning = "dependency suggestion generation had safe failed scopes"
            if os.environ.get("MYROLL_E2E_STRICT_DEPENDENCIES") == "1":
                raise RuntimeError(warning)
            report["product_quality_warnings"].append(warning)
        if not any(dependency_body.get(key) for key in ("generated", "updated", "linked_prior")):
            warning = "dependency suggestion generation produced zero cards"
            if os.environ.get("MYROLL_E2E_STRICT_DEPENDENCIES") == "1":
                raise RuntimeError(warning)
            report["product_quality_warnings"].append(warning)

        progress = client.patch(
            f"/api/campaigns/{campaign['id']}/adventure-sections/{selected[0]['id']}/progress",
            json={"stage": "current"},
        )
        report["progress_current_status"] = progress.status_code
        if progress.status_code != 200:
            report["progress_current_error"] = _json_response(progress)
            raise RuntimeError("progress current mark failed")

        packet = client.post(
            f"/api/campaigns/{campaign['id']}/adventure-sources/{source['id']}/prep-context-packets/preview"
        )
        report["prep_packet_status"] = packet.status_code
        packet_body = _json_response(packet)
        if packet.status_code != 201:
            report["prep_packet_error"] = packet_body
            raise RuntimeError("prep context packet preview failed")
        report["prep_packet_hash"] = packet_body.get("packet_hash")
        report["prep_packet_window_hash"] = packet_body.get("eligibility_window_hash")
        buckets = packet_body.get("packet", {}).get("buckets", {}) if isinstance(packet_body.get("packet"), dict) else {}
        report["prep_packet_bucket_counts"] = {
            key: len(value) for key, value in buckets.items() if isinstance(value, list)
        }
        if not packet_body.get("usable_for_6b1"):
            raise RuntimeError(f"prep packet was not usable for 6B-1: {packet_body.get('stale_reasons')}")

        draft_body = _post_or_fail(
            client,
            report,
            "prep_draft",
            f"/api/campaigns/{campaign['id']}/prep-context-packets/{packet_body['id']}/prep-drafts/generate",
            json_body={"provider_profile_id": provider_id, "confirm_provider_send": True},
        )
        report["prep_draft_latest_status"] = draft_body.get("latest_generation_status")
        report["prep_draft_failure"] = {
            "code": draft_body.get("latest_safe_error_code"),
            "message": draft_body.get("latest_safe_error_message"),
        }
        report["prep_draft_hashes"] = {
            "provider_payload_hash": (draft_body.get("latest_generation") or {}).get("provider_payload_hash"),
            "rendered_prompt_hash": (draft_body.get("latest_generation") or {}).get("rendered_prompt_hash"),
        }
        if draft_body.get("latest_generation_status") != "succeeded" or not draft_body.get("latest_usable_draft_id"):
            raise RuntimeError("prep draft generation did not produce a usable draft")
        draft_detail = client.get(f"/api/campaigns/{campaign['id']}/prep-drafts/{draft_body['latest_usable_draft_id']}")
        report["prep_draft_detail_status"] = draft_detail.status_code
        draft_detail_body = _json_response(draft_detail)
        if draft_detail.status_code != 200:
            report["prep_draft_detail_error"] = draft_detail_body
            raise RuntimeError("prep draft detail fetch failed")
        report["prep_draft_block_count"] = len(draft_detail_body.get("blocks", []))
        if not draft_detail_body.get("blocks"):
            raise RuntimeError("prep draft contains no blocks")
        first_block = draft_detail_body["blocks"][0]
        saved_prep_body = _post_or_fail(
            client,
            report,
            "saved_prep",
            f"/api/campaigns/{campaign['id']}/prep-drafts/{draft_detail_body['id']}/saved-prep-blocks",
            json_body={
                "blocks": [
                    {
                        "block_id": first_block["id"],
                        "edit_version": first_block["edit_version"],
                        "content_hash": first_block["current_content_hash"],
                    }
                ]
            },
        )
        report["saved_prep_count"] = len(saved_prep_body.get("saved_prep_blocks", []))
        if report["saved_prep_count"] != 1:
            raise RuntimeError("saved prep snapshot was not created")
        saved_prep_block = saved_prep_body["saved_prep_blocks"][0]

        merged_body = _post_or_fail(
            client,
            report,
            "merged_prep_packet",
            f"/api/campaigns/{campaign['id']}/prep-merged-context-packets/preview",
            json_body={
                "source_id": source["id"],
                "scope_kind": "campaign",
                "saved_prep_block_ids": [saved_prep_block["id"]],
            },
        )
        report["merged_prep_packet_hash"] = merged_body.get("packet_hash")
        report["merged_prep_scope_hash"] = merged_body.get("scope_hash")
        report["merged_prep_selection_hash"] = merged_body.get("selection_hash")
        merged_buckets = merged_body.get("packet", {}).get("buckets", {}) if isinstance(merged_body.get("packet"), dict) else {}
        report["merged_prep_bucket_counts"] = {
            key: len(value) for key, value in merged_buckets.items() if isinstance(value, list)
        }
        if not merged_body.get("usable_for_6b4"):
            raise RuntimeError(f"merged prep packet was not usable for 6B-4: {merged_body.get('stale_reasons')}")

        session_prep_body = _post_or_fail(
            client,
            report,
            "session_prep_draft",
            f"/api/campaigns/{campaign['id']}/prep-merged-context-packets/{merged_body['id']}/session-prep-drafts/generate",
            json_body={"provider_profile_id": provider_id, "confirm_provider_send": True},
        )
        report["session_prep_draft_latest_status"] = session_prep_body.get("latest_generation_status")
        report["session_prep_draft_failure"] = {
            "code": session_prep_body.get("latest_safe_error_code"),
            "message": session_prep_body.get("latest_safe_error_message"),
        }
        report["session_prep_draft_hashes"] = {
            "provider_payload_hash": (session_prep_body.get("latest_generation") or {}).get("provider_payload_hash"),
            "rendered_prompt_hash": (session_prep_body.get("latest_generation") or {}).get("rendered_prompt_hash"),
        }
        if session_prep_body.get("latest_generation_status") != "succeeded" or not session_prep_body.get("latest_usable_draft_id"):
            raise RuntimeError("session prep draft generation did not produce a usable draft")
        session_prep_detail = client.get(
            f"/api/campaigns/{campaign['id']}/session-prep-drafts/{session_prep_body['latest_usable_draft_id']}"
        )
        report["session_prep_draft_detail_status"] = session_prep_detail.status_code
        session_prep_detail_body = _json_response(session_prep_detail)
        if session_prep_detail.status_code != 200:
            report["session_prep_draft_detail_error"] = session_prep_detail_body
            raise RuntimeError("session prep draft detail fetch failed")
        session_blocks = session_prep_detail_body.get("blocks", [])
        report["session_prep_draft_block_count"] = len(session_blocks)
        report["session_prep_draft_block_types"] = [block.get("block_type") for block in session_blocks]
        if not session_blocks:
            raise RuntimeError("session prep draft contains no blocks")
        first_session_block = session_blocks[0]
        saved_session_prep = _post_or_fail(
            client,
            report,
            "saved_session_prep",
            f"/api/campaigns/{campaign['id']}/session-prep-drafts/{session_prep_detail_body['id']}/saved-session-prep-blocks",
            json_body={
                "blocks": [
                    {
                        "block_id": first_session_block["id"],
                        "edit_version": first_session_block["edit_version"],
                        "content_hash": first_session_block["current_content_hash"],
                    }
                ]
            },
        )
        saved_session_blocks = saved_session_prep.get("saved_session_prep_blocks", [])
        report["saved_session_prep_count"] = len(saved_session_blocks)
        report["saved_session_prep_types"] = [block.get("saved_session_prep_type") for block in saved_session_blocks]
        if not saved_session_blocks:
            raise RuntimeError("session prep save did not create a saved session prep snapshot")

        bodies = "\n".join(str(block.get("current_body_markdown", "")) for block in draft_detail_body.get("blocks", []))
        if re.search(r"\b(the party|players?)\s+(has|have|knows?|cleared|found|killed|learned|revealed)\b", bodies, flags=re.IGNORECASE):
            report["product_quality_warnings"].append("prep draft body may contain played/canon-style claims")
        if re.search(r"\b(must preserve|must keep|required to preserve)\b", bodies, flags=re.IGNORECASE):
            report["product_quality_warnings"].append("prep draft body may turn advisory foresight into instruction")
        session_bodies = "\n".join(str(block.get("current_body_markdown", "")) for block in session_blocks)
        if re.search(r"\b(the party|players?)\s+(has|have|knows?|cleared|found|killed|learned|revealed)\b", session_bodies, flags=re.IGNORECASE):
            report["product_quality_warnings"].append("session prep draft body may contain played/canon-style claims")
        if re.search(r"\b(resolve this by|resolve by|fix this by|move .* to)\b", session_bodies, flags=re.IGNORECASE):
            report["product_quality_warnings"].append("session prep draft body may contain conflict-resolution wording")
        if re.search(r"\b(must preserve|must keep|required to preserve)\b", session_bodies, flags=re.IGNORECASE):
            report["product_quality_warnings"].append("session prep draft body may turn advisory foresight into instruction")

        with sqlite3.connect(settings.db_path) as connection:
            report["artifact_counts"] = [
                {"artifact_kind": row[0], "review_status": row[1], "stale": row[2], "is_current": row[3], "count": row[4]}
                for row in connection.execute(
                    "SELECT artifact_kind, review_status, stale, is_current, COUNT(*) FROM adventure_spine_artifacts GROUP BY artifact_kind, review_status, stale, is_current"
                )
            ]
            report["llm_runs"] = [
                {"task_kind": row[0], "status": row[1], "error_code": row[2], "duration_ms": row[3], "metadata": json.loads(row[4] or "{}")}
                for row in connection.execute("SELECT task_kind, status, error_code, duration_ms, request_metadata_json FROM llm_runs ORDER BY created_at")
            ]
            report["rollup_raw_source_marker_payload_count"] = connection.execute(
                "SELECT COUNT(*) FROM llm_runs WHERE task_kind LIKE 'adventure.spine.rollup%' AND COALESCE(request_json, '') LIKE ?",
                ("%ADVENTURE AS WRITTEN - NOT CAMPAIGN CANON%",),
            ).fetchone()[0]
            report["dependency_scope_counts"] = [
                {"scope_type": row[0], "run_status": row[1], "stale": row[2], "count": row[3]}
                for row in connection.execute(
                    "SELECT scope_type, run_status, stale, COUNT(*) FROM adventure_dependency_generation_scopes GROUP BY scope_type, run_status, stale"
                )
            ]
            report["dependency_card_counts"] = [
                {"review_status": row[0], "direction": row[1], "suggested_impact": row[2], "stale": row[3], "count": row[4]}
                for row in connection.execute(
                    "SELECT review_status, direction, suggested_impact, stale, COUNT(*) FROM adventure_dependency_cards GROUP BY review_status, direction, suggested_impact, stale"
                )
            ]
            report["dependency_raw_source_marker_payload_count"] = connection.execute(
                "SELECT COUNT(*) FROM llm_runs WHERE task_kind LIKE 'adventure.dependency.%' AND COALESCE(request_json, '') LIKE ?",
                ("%ADVENTURE AS WRITTEN - NOT CAMPAIGN CANON%",),
            ).fetchone()[0]
            report["prep_draft_counts"] = [
                {"status": row[0], "count": row[1]}
                for row in connection.execute("SELECT status, COUNT(*) FROM prep_draft_packets GROUP BY status")
            ]
            report["prep_draft_block_counts"] = [
                {"block_type": row[0], "status": row[1], "count": row[2]}
                for row in connection.execute("SELECT block_type, status, COUNT(*) FROM prep_draft_blocks GROUP BY block_type, status")
            ]
            report["saved_prep_counts"] = [
                {"saved_prep_type": row[0], "status": row[1], "count": row[2]}
                for row in connection.execute("SELECT saved_prep_type, status, COUNT(*) FROM saved_prep_blocks GROUP BY saved_prep_type, status")
            ]
            report["prep_draft_full_diagnostic_payload_count"] = connection.execute(
                "SELECT COUNT(*) FROM llm_runs WHERE task_kind = 'adventure.prep.draft_blocks' AND COALESCE(request_json, '') LIKE ?",
                ("%section_excluded_from_prep_context_packet%section%",),
            ).fetchone()[0]
            report["merged_prep_counts"] = [
                {"status": row[0], "redacted": row[1], "count": row[2]}
                for row in connection.execute("SELECT status, redacted, COUNT(*) FROM prep_merged_context_packets GROUP BY status, redacted")
            ]
            report["session_prep_draft_counts"] = [
                {"status": row[0], "redacted": row[1], "count": row[2]}
                for row in connection.execute("SELECT status, redacted, COUNT(*) FROM session_prep_draft_packets GROUP BY status, redacted")
            ]
            report["session_prep_draft_block_counts"] = [
                {"block_type": row[0], "status": row[1], "redacted": row[2], "count": row[3]}
                for row in connection.execute(
                    "SELECT block_type, status, redacted, COUNT(*) FROM session_prep_draft_blocks GROUP BY block_type, status, redacted"
                )
            ]
            report["saved_session_prep_counts"] = [
                {"saved_session_prep_type": row[0], "status": row[1], "redacted": row[2], "count": row[3]}
                for row in connection.execute(
                    "SELECT saved_session_prep_type, status, redacted, COUNT(*) FROM saved_session_prep_blocks GROUP BY saved_session_prep_type, status, redacted"
                )
            ]
        if report["rollup_raw_source_marker_payload_count"]:
            raise RuntimeError("rollup prompt unexpectedly contained raw-source marker")
        if report["dependency_raw_source_marker_payload_count"]:
            raise RuntimeError("dependency prompt unexpectedly contained raw-source marker")
    except Exception as exc:  # noqa: BLE001
        report["failures"].append(str(exc))
        _write_report(run_root, report)
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 1

    _write_report(run_root, report)
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
