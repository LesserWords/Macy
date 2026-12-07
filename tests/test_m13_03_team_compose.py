"""M13-03 Red->Green tests: Turnkey Team Compose, Pocket zero-bloat, Caddy & Runbook."""

from __future__ import annotations

from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
INFRA = ROOT / "infra"


def test_pocket_compose_preserves_two_container_default_with_opt_in_mcp() -> None:
    """Pocket keeps only db + macy active by default; mcp is strictly opt-in under --profile mcp."""
    pocket = yaml.safe_load((INFRA / "compose.pocket.yaml").read_text(encoding="utf-8"))
    services = pocket["services"]

    default_services = {name for name, cfg in services.items() if not cfg.get("profiles")}
    assert default_services == {"db", "macy"}

    assert "mcp" in services
    assert services["mcp"].get("profiles") == ["mcp"]
    assert "db" in services["mcp"].get("depends_on", {})


def test_team_compose_enforces_security_auto_migrate_and_backups() -> None:
    """compose.team.yaml provides turnkey HTTPS, internal DB, team-collab, remote MCP & backups."""
    team_path = INFRA / "compose.team.yaml"
    assert team_path.is_file(), "infra/compose.team.yaml must exist"
    team_text = team_path.read_text(encoding="utf-8")
    team = yaml.safe_load(team_text)

    services = team["services"]
    assert {"db", "studio", "mcp", "worker", "caddy", "backup"} <= set(services.keys())

    # Database and worker must never publish host ports
    assert not services["db"].get("ports")
    assert not services["worker"].get("ports")
    assert not services["mcp"].get("ports")

    # Caddy exposes 80/443 only
    caddy_ports = [str(p) for p in services["caddy"].get("ports", [])]
    assert any(":80" in p for p in caddy_ports)
    assert any(":443" in p for p in caddy_ports)

    # Auto-migrations, Pocket secret bootstrap, and team-collab enabled by default
    app_env = services["studio"]["environment"]
    assert str(app_env.get("AUTO_MIGRATE")).lower() == "true"
    assert str(app_env.get("POCKET_MODE")).lower() == "true"
    assert "team-collab" in str(app_env.get("MACY_DEFAULT_CAPABILITIES", ""))

    # No test identities or hardcoded secrets
    assert "MACY_TEST_USER_EMAIL" not in team_text
    assert "sk-or-" not in team_text


def test_caddyfile_ci_and_runbook_cover_team_deployment() -> None:
    """Caddyfile routes MCP + Studio (ADR-041), CI checks compose.team, Runbook covers VPS."""
    caddyfile = (INFRA / "Caddyfile").read_text(encoding="utf-8")
    assert "@mcp path /mcp* /.well-known/oauth-protected-resource*" in caddyfile
    assert "reverse_proxy mcp:8765" in caddyfile
    assert "reverse_proxy studio:8000" in caddyfile

    ci_yml = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "compose.team.yaml" in ci_yml
    assert "compose.pocket.yaml --profile mcp" in ci_yml

    runbook = (ROOT / "docs" / "runbook.md").read_text(encoding="utf-8")
    assert "Coolify" in runbook
    assert "Dokploy" in runbook
    assert "compose.team.yaml" in runbook
    assert "```mermaid" in runbook
