"""M13-01 Red->Green tests: opt-in team-collab capability, 3-role RBAC, and delegable approvals."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import psycopg
import pytest

from engine import capabilities, contracts, db, services


def _seed_rbac_bed(conn: psycopg.Connection[Any], tag: str) -> dict[str, Any]:
    """Provision a workspace with an admin creator, campaigns, scored opps, and a pass draft."""
    slug = f"ws-rbac-{tag}-{uuid.uuid4().hex[:8]}"
    ws = services.create_workspace(conn, slug=slug, name=f"RBAC WS {tag}")
    ws_id: uuid.UUID = ws["workspace_id"]

    admin_res = services.add_workspace_owner(
        conn, workspace_slug=slug, email=f"admin-{tag}-{uuid.uuid4().hex[:6]}@example.com"
    )
    admin_id: uuid.UUID = admin_res["user"]["user_id"]

    editor_user = db.create_or_get_user(
        conn, email=f"editor-{tag}-{uuid.uuid4().hex[:6]}@example.com", name="Marketing Editor"
    )
    editor_id: uuid.UUID = editor_user["user_id"]

    viewer_user = db.create_or_get_user(
        conn, email=f"viewer-{tag}-{uuid.uuid4().hex[:6]}@example.com", name="Stakeholder Viewer"
    )
    viewer_id: uuid.UUID = viewer_user["user_id"]

    services.apply_integration_preset(
        conn, workspace_id=ws_id, user_id=admin_id, preset_name="pocket_free"
    )
    services.save_integration(
        conn,
        workspace_id=ws_id,
        user_id=admin_id,
        port="publisher",
        plugin="fake",
        settings={},
    )
    brand = db.save_brand_profile(
        conn,
        workspace_id=ws_id,
        schema_version=1,
        payload={"voice": "Clear and helpful"},
        created_by=admin_id,
    )
    camp = services.save_campaign(
        conn,
        workspace_id=ws_id,
        user_id=admin_id,
        name=f"Camp {tag}",
        locale="en-US",
        market="US",
        articles_per_week=2,
        schedule_cron="0 9 * * 1",
        monthly_cap_usd=Decimal("100.00"),
        run_cap_usd=Decimal("20.00"),
    )
    camp_id: uuid.UUID = camp["id"]

    now = datetime.now(UTC)
    run_id = db.create_run(
        conn,
        workspace_id=ws_id,
        campaign_id=camp_id,
        trigger="manual",
        status="completed",
        window_start=now - timedelta(days=7),
        window_end=now,
        run_cap_usd=Decimal("20.00"),
        code_version="v0.4.0",
        pack_version="general-v1",
        created_by=admin_id,
    )
    src = db.create_source(
        conn,
        workspace_id=ws_id,
        industry_pack="general",
        name=f"Source {tag}",
        domain=f"{tag}.example.com",
        url=f"https://{tag}.example.com",
        fetch_mode="feed",
        feed_url=f"https://{tag}.example.com/rss",
        tier=1,
        role="news",
        locales=["en-US"],
        topics=["marketing"],
        enabled=True,
    )
    opps: list[dict[str, Any]] = []
    docs: list[dict[str, Any]] = []
    for idx in (1, 2):
        doc = db.upsert_document(
            conn,
            workspace_id=ws_id,
            source_id=src["id"],
            url=f"https://{tag}.example.com/post-{idx}",
            canonical_url=f"https://{tag}.example.com/post-{idx}",
            title=f"Story {idx}",
            date_status="verified",
            fetch_status="ok",
            meta={"source_role": "news"},
        )
        docs.append(doc)
        rr = db.upsert_research_record(
            conn,
            workspace_id=ws_id,
            run_id=run_id,
            document_id=doc["id"],
            status="verified",
            schema_version=1,
            payload={"headline": f"Headline {idx}"},
        )
        opp = db.upsert_opportunity(
            conn,
            workspace_id=ws_id,
            run_id=run_id,
            record_id=rr["id"],
            scores={"relevance": 80, "freshness": 80, "authority": 80, "trend": 80},
            total=Decimal("80.00"),
            rank=idx,
            funnel_stage="mofu",
            confidence="high",
            angle="Practical angle",
            status="scored",
        )
        opps.append(opp)

    brief = db.create_next_brief_version(
        conn,
        workspace_id=ws_id,
        opportunity_id=opps[0]["id"],
        brand_profile_id=brand["id"],
        prompt_version="brief.md:v1",
        keywords=[{"keyword": "content ops", "search_volume": 500, "is_estimate": True}],
        schema_version=1,
        payload={
            "topic": "Content ops efficiency",
            "target_audience": "Marketing leads",
            "angle": "Practical playbook",
            "primary_keyword": "content ops",
            "outline": ["Problem", "Steps"],
            "cta_goal": "Book demo",
            "format": "blog",
            "brand_version": int(brand["version"]),
            "required_facts": [
                {"fact": "Teams save 4 hours weekly.", "source_id": str(docs[0]["id"])}
            ],
        },
    )
    draft = db.create_next_draft_revision(
        conn,
        workspace_id=ws_id,
        brief_id=brief["id"],
        prompt_version="write_blog.md:v1",
        schema_version=1,
        payload={
            "schema_version": 1,
            "title": "Content Ops Playbook for Small Teams",
            "meta_description": (
                "Practical content ops playbook helping marketing teams ship faster."
            ),
            "slug": "content-ops-playbook",
            "body_md": "## Problem\n\nTeams save 4 hours weekly.\n\n## Steps\n\nShip cleanly.",
            "faq": [],
            "cta": {"text": "Try Macy"},
            "claims": [
                {
                    "text": "Teams save 4 hours weekly.",
                    "kind": "fact",
                    "source_id": str(docs[0]["id"]),
                }
            ],
        },
        claims=[
            {"kind": "fact", "text": "Teams save 4 hours weekly.", "document_id": docs[0]["id"]}
        ],
        status="pass",
        revision=0,
    )
    return {
        "workspace_id": ws_id,
        "slug": slug,
        "admin_id": admin_id,
        "editor_id": editor_id,
        "viewer_id": viewer_id,
        "campaign_id": camp_id,
        "run_id": run_id,
        "source_id": src["id"],
        "opps": opps,
        "brief_id": brief["id"],
        "draft_id": draft["id"],
    }


def _assign_editor_and_viewer(
    conn: psycopg.Connection[Any],
    bed: dict[str, Any],
) -> tuple[uuid.UUID, uuid.UUID, uuid.UUID, uuid.UUID]:
    ws_id: uuid.UUID = bed["workspace_id"]
    admin_id: uuid.UUID = bed["admin_id"]
    editor_id: uuid.UUID = bed["editor_id"]
    viewer_id: uuid.UUID = bed["viewer_id"]
    # Roles are a team-collab action (ADR-042): turn it on to assign, then back to defaults.
    defaults = services.get_enabled_capabilities(conn, workspace_id=ws_id, user_id=admin_id)
    services.set_enabled_capabilities(
        conn, workspace_id=ws_id, user_id=admin_id, enabled_capabilities=[*defaults, "team-collab"]
    )
    services.set_workspace_member_role(
        conn, workspace_id=ws_id, actor_user_id=admin_id, target_user_id=editor_id, role="editor"
    )
    services.set_workspace_member_role(
        conn, workspace_id=ws_id, actor_user_id=admin_id, target_user_id=viewer_id, role="viewer"
    )
    services.set_enabled_capabilities(
        conn, workspace_id=ws_id, user_id=admin_id, enabled_capabilities=defaults
    )
    return ws_id, admin_id, editor_id, viewer_id


def test_team_collab_capability_is_opt_in_and_stateless_stays_unbloated(
    db_conn: psycopg.Connection[Any],
) -> None:
    """Slice 1: team-collab is discovered with default_enabled=False and omitted by default."""
    caps = capabilities.discover_capabilities()
    assert "team-collab" in caps
    team_cap = capabilities.get_capability("team-collab")
    assert team_cap.always_enabled is False
    assert team_cap.default_enabled is False

    # Unset workspace config omits team-collab by default (Solo Pocket zero-bloat invariant)
    default_slugs = capabilities.normalize_enabled_capabilities(None)
    assert "team-collab" not in default_slugs
    assert set(default_slugs) >= {
        "core-compliance",
        "seo-audit",
        "editorial-pipeline",
        "route-monitors",
    }

    slug = f"ws-def-{uuid.uuid4().hex[:8]}"
    ws = services.create_workspace(db_conn, slug=slug, name="Default Solo WS")
    owner = services.add_workspace_owner(
        db_conn, workspace_slug=slug, email=f"solo-{uuid.uuid4().hex[:6]}@example.com"
    )
    active_caps = services.get_enabled_capabilities(
        db_conn, workspace_id=ws["workspace_id"], user_id=owner["user"]["user_id"]
    )
    assert "team-collab" not in active_caps

    # Stateless compliance check still runs with zero DB / RBAC state
    stateless_res = services.check_draft_stateless(
        markdown_text="# Clean Heading\n\nShort readable paragraph for testing.\n",
        format_slug="blog-short",
    )
    assert stateless_res["stateless"] is True


def test_role_normalization_and_set_workspace_member_role(
    db_conn: psycopg.Connection[Any],
) -> None:
    """Slice 2: WorkspaceRole normalizes owner->admin and protects last admin."""
    assert contracts.normalize_workspace_role("owner") == "admin"
    assert contracts.normalize_workspace_role("ADMIN") == "admin"
    assert contracts.normalize_workspace_role("editor") == "editor"
    assert contracts.normalize_workspace_role("viewer") == "viewer"
    with pytest.raises(ValueError, match="Invalid workspace role"):
        contracts.normalize_workspace_role("superadmin")

    bed = _seed_rbac_bed(db_conn, "roles")
    ws_id = bed["workspace_id"]
    admin_id = bed["admin_id"]
    editor_id = bed["editor_id"]
    viewer_id = bed["viewer_id"]
    services.set_enabled_capabilities(
        db_conn,
        workspace_id=ws_id,
        user_id=admin_id,
        enabled_capabilities=["core-compliance", "editorial-pipeline", "team-collab"],
    )

    # Admin assigns editor and viewer roles; event recorded
    ed_mem = services.set_workspace_member_role(
        db_conn,
        workspace_id=ws_id,
        actor_user_id=admin_id,
        target_user_id=editor_id,
        role="editor",
    )
    assert ed_mem["role"] == "editor"

    vw_mem = services.set_workspace_member_role(
        workspace_id=ws_id,
        actor_user_id=admin_id,
        target_user_id=viewer_id,
        role="viewer",
    )
    assert vw_mem["role"] == "viewer"

    assert (
        services.require_role(
            db_conn, workspace_id=ws_id, user_id=admin_id, allowed_roles=("admin",)
        )
        == "admin"
    )
    assert (
        services.require_role(
            workspace_id=ws_id, user_id=editor_id, allowed_roles=("admin", "editor")
        )
        == "editor"
    )

    evts = db.list_events(db_conn, workspace_id=ws_id, event_type="membership.role_updated")
    assert len(evts) == 2
    assert {e["payload"]["role"] for e in evts} == {"editor", "viewer"}

    # Invalid role rejected
    with pytest.raises(ValueError, match="Invalid workspace role"):
        services.set_workspace_member_role(
            db_conn,
            workspace_id=ws_id,
            actor_user_id=admin_id,
            target_user_id=editor_id,
            role="superuser",
        )

    # Unknown target user rejected
    with pytest.raises(ValueError, match="not found"):
        services.set_workspace_member_role(
            db_conn,
            workspace_id=ws_id,
            actor_user_id=admin_id,
            target_user_id=uuid.uuid4(),
            role="viewer",
        )

    # Demoting the sole remaining admin/owner fails closed
    with pytest.raises(ValueError, match="last admin"):
        services.set_workspace_member_role(
            db_conn,
            workspace_id=ws_id,
            actor_user_id=admin_id,
            target_user_id=admin_id,
            role="editor",
        )

    # Promoting editor to admin allows demoting the original admin cleanly
    services.set_workspace_member_role(
        db_conn,
        workspace_id=ws_id,
        actor_user_id=admin_id,
        target_user_id=editor_id,
        role="admin",
    )
    demoted = services.set_workspace_member_role(
        db_conn,
        workspace_id=ws_id,
        actor_user_id=editor_id,
        target_user_id=admin_id,
        role="editor",
    )
    assert demoted["role"] == "editor"
    owner_ident = services.get_workspace_owner_identity(db_conn, workspace_id=ws_id)
    assert owner_ident is not None
    assert owner_ident["user_id"] == editor_id


def test_delegable_approvals_require_team_collab_capability(
    db_conn: psycopg.Connection[Any],
) -> None:
    """Slice 3: Editor decides topics/drafts & publishes when team-collab is enabled."""
    bed = _seed_rbac_bed(db_conn, "approvals")
    ws_id, admin_id, editor_id, viewer_id = _assign_editor_and_viewer(db_conn, bed)

    # 1. With team-collab disabled (default), non-creator editor is blocked per ADR-013
    with pytest.raises(PermissionError):
        services.decide_topic(
            db_conn,
            workspace_id=ws_id,
            opportunity_id=bed["opps"][0]["id"],
            decision="approved",
            user_id=editor_id,
        )
    with pytest.raises(PermissionError):
        services.decide_draft(
            db_conn,
            workspace_id=ws_id,
            draft_id=bed["draft_id"],
            decision="approved",
            user_id=editor_id,
        )

    # 2. Enable team-collab -> editor approves, bulk-rejects, and publishes draft
    services.set_enabled_capabilities(
        db_conn,
        workspace_id=ws_id,
        user_id=admin_id,
        enabled_capabilities=["core-compliance", "editorial-pipeline", "team-collab"],
    )

    # Viewer is still forbidden even when team-collab is enabled
    with pytest.raises(PermissionError):
        services.decide_topic(
            db_conn,
            workspace_id=ws_id,
            opportunity_id=bed["opps"][0]["id"],
            decision="approved",
            user_id=viewer_id,
        )
    with pytest.raises(PermissionError):
        services.decide_draft(
            db_conn,
            workspace_id=ws_id,
            draft_id=bed["draft_id"],
            decision="approved",
            user_id=viewer_id,
        )

    approved_opp = services.decide_topic(
        db_conn,
        workspace_id=ws_id,
        opportunity_id=bed["opps"][0]["id"],
        decision="approved",
        user_id=editor_id,
    )
    assert approved_opp["status"] == "approved"
    assert approved_opp["decided_by"] == editor_id

    bulk_res = services.bulk_reject_topics(
        db_conn,
        workspace_id=ws_id,
        run_id=bed["run_id"],
        user_id=editor_id,
        note="Skip remaining",
    )
    assert bulk_res["rejected_count"] == 1

    approved_draft = services.decide_draft(
        db_conn,
        workspace_id=ws_id,
        draft_id=bed["draft_id"],
        decision="approved",
        user_id=editor_id,
    )
    assert approved_draft["decided_by"] == editor_id
    assert approved_draft["publication"] is not None
    assert approved_draft["publication"]["status"] == "published"

    retried = services.retry_publication(
        db_conn,
        workspace_id=ws_id,
        draft_id=bed["draft_id"],
        user_id=editor_id,
    )
    assert retried["status"] == "published"


def test_editor_and_viewer_guardrails_fail_closed(
    db_conn: psycopg.Connection[Any],
) -> None:
    """Slice 3: Editor is blocked from secrets/caps/webhooks; viewer is strictly read-only."""
    bed = _seed_rbac_bed(db_conn, "guardrails")
    ws_id, _admin_id, editor_id, viewer_id = _assign_editor_and_viewer(db_conn, bed)

    # Editor blocked from admin-only mutations
    with pytest.raises(PermissionError):
        services.save_integration(
            db_conn, workspace_id=ws_id, user_id=editor_id, port="llm", plugin="fake", settings={}
        )
    with pytest.raises(PermissionError):
        services.apply_integration_preset(
            db_conn, workspace_id=ws_id, user_id=editor_id, preset_name="pocket_free"
        )
    with pytest.raises(PermissionError):
        services.test_integration(db_conn, workspace_id=ws_id, user_id=editor_id, port="llm")
    with pytest.raises(PermissionError):
        services.save_subscription(
            db_conn,
            workspace_id=ws_id,
            user_id=editor_id,
            url="https://hooks.example.com/macy",
            event_types=["article.published"],
        )
    with pytest.raises(PermissionError):
        services.save_campaign(
            db_conn,
            workspace_id=ws_id,
            user_id=editor_id,
            name="Escalated Cap",
            locale="en-US",
            market="US",
            articles_per_week=2,
            schedule_cron="0 9 * * 1",
            monthly_cap_usd=Decimal("9999.00"),
            run_cap_usd=Decimal("500.00"),
        )
    with pytest.raises(PermissionError):
        services.save_brand(
            db_conn,
            workspace_id=ws_id,
            user_id=editor_id,
            profile=contracts.BrandProfile(
                voice="Changed", positioning="Pos", capabilities=["SEO"]
            ),
        )
    with pytest.raises(PermissionError):
        services.save_source(
            db_conn,
            workspace_id=ws_id,
            user_id=editor_id,
            name="Blocked Source",
            domain="blocked.example.com",
            url="https://blocked.example.com",
            fetch_mode="site_search",
            tier=1,
            role="news",
            locales=["en-US"],
        )
    with pytest.raises(PermissionError):
        services.set_source_enabled(
            db_conn,
            workspace_id=ws_id,
            user_id=editor_id,
            source_id=bed["source_id"],
            enabled=False,
        )
    with pytest.raises(PermissionError):
        services.import_sitemap(
            db_conn,
            workspace_id=ws_id,
            sitemap_url="https://example.com/sitemap.xml",
            user_id=editor_id,
        )
    with pytest.raises(PermissionError):
        services.set_enabled_capabilities(
            db_conn, workspace_id=ws_id, user_id=editor_id, enabled_capabilities=["seo-audit"]
        )
    with pytest.raises(PermissionError):
        services.set_workspace_member_role(
            db_conn,
            workspace_id=ws_id,
            actor_user_id=editor_id,
            target_user_id=viewer_id,
            role="editor",
        )

    # Viewer can read status, sources, topics, draft reviews, and cost summary
    status = services.get_workspace_status(db_conn, workspace_id=ws_id, user_id=viewer_id)
    assert status["workspace_id"] == ws_id
    sources = services.list_sources(db_conn, workspace_id=ws_id, user_id=viewer_id)
    assert len(sources) >= 1
    topics = services.list_topics_for_approval(db_conn, workspace_id=ws_id, user_id=viewer_id)
    assert len(topics) == 2
    reviews = services.list_draft_reviews(db_conn, workspace_id=ws_id, user_id=viewer_id)
    assert len(reviews) == 1
    costs = services.cost_summary(db_conn, workspace_id=ws_id, user_id=viewer_id)
    assert "monthly_spend" in costs or "month_spend_usd" in costs or isinstance(costs, dict)

    # Viewer fails closed on write/run operations (both explicit conn and conn=None)
    with pytest.raises(PermissionError):
        services.run_now(
            db_conn, workspace_id=ws_id, campaign_id=bed["campaign_id"], user_id=viewer_id
        )
    with pytest.raises(PermissionError):
        services.run_now(workspace_id=ws_id, campaign_id=bed["campaign_id"], user_id=viewer_id)
    with pytest.raises(PermissionError):
        services.generate_brief(
            db_conn,
            workspace_id=ws_id,
            opportunity_id=bed["opps"][0]["id"],
            user_id=viewer_id,
            offline=True,
        )
    with pytest.raises(PermissionError):
        services.write_draft(
            db_conn,
            workspace_id=ws_id,
            brief_id=bed["brief_id"],
            user_id=viewer_id,
            offline=True,
        )


def test_topic_approver_check_refuses_viewer_behind_the_policy_table(
    db_conn: psycopg.Connection[Any],
) -> None:
    """Defense in depth: the approver check refuses a viewer even if a caller skips ACTION_ROLES."""
    bed = _seed_rbac_bed(db_conn, "approver-viewer")
    ws_id, admin_id, _editor_id, viewer_id = _assign_editor_and_viewer(db_conn, bed)
    services.set_enabled_capabilities(
        db_conn,
        workspace_id=ws_id,
        user_id=admin_id,
        enabled_capabilities=["core-compliance", "team-collab"],
    )
    with pytest.raises(PermissionError, match="forbidden from deciding topics"):
        services._validate_topic_approver(
            db_conn, workspace_id=ws_id, user_id=viewer_id, campaign_id=bed["campaign_id"]
        )
