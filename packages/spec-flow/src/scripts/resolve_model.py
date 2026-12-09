#!/usr/bin/env python3
"""Deterministic, provider-agnostic model router for spec-flow."""

import argparse
import json
import os
import shlex
import sys
from pathlib import Path
from typing import Any, Dict, Optional

TIER_RANK = {"skip": 0, "fast": 1, "balanced": 2, "strong": 3, "max": 4}
RANK_TIER = {v: k for k, v in TIER_RANK.items()}


def load_json(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        with path.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Invalid JSON in {path}: {exc}") from exc


def deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    result = dict(base)
    for key, val in override.items():
        if isinstance(val, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], val)
        else:
            result[key] = val
    return result


def resolve_role_tier(
    data: Dict[str, Any], role: str, level: str, retry: bool
) -> str:
    roles = data.get("roles", {})
    if role not in roles:
        valid = ", ".join(sorted(roles.keys()))
        raise SystemExit(f"Unknown role '{role}'. Valid roles: {valid}")

    role_cfg = roles[role]
    if isinstance(role_cfg, str):
        tier = role_cfg
    else:
        if retry and "retry2" in role_cfg:
            tier = role_cfg["retry2"]
        elif level in role_cfg:
            tier = role_cfg[level]
        else:
            tier = role_cfg.get("default", "balanced")

    if role == "reviewer":
        dev_tier = resolve_role_tier(data, "developer", level, retry=False)
        if TIER_RANK.get(tier, 0) < TIER_RANK.get(dev_tier, 0):
            tier = dev_tier

    return tier


def detect_provider(explicit: Optional[str]) -> str:
    if explicit and explicit != "auto":
        return explicit
    env_provider = os.environ.get("SPEC_FLOW_PROVIDER", "").strip()
    if env_provider:
        return env_provider
    if os.environ.get("CLAUDECODE") or os.environ.get("CLAUDE_CODE_ENTRYPOINT"):
        return "claude-code"
    return "antigravity"


def main() -> None:
    parser = argparse.ArgumentParser(description="Resolve model for spec-flow role")
    parser.add_argument("--role", required=True, help="Actor/task role")
    parser.add_argument(
        "--provider",
        default="auto",
        help="Provider name (antigravity, claude-code, or auto)",
    )
    parser.add_argument(
        "--level",
        default="medium",
        choices=["light", "medium", "high"],
        help="Spec level",
    )
    parser.add_argument(
        "--retry",
        action="store_true",
        help="Apply second-retry escalation if configured",
    )
    parser.add_argument(
        "--repo-config",
        default="",
        help="Path to repo .spec-flow/config.json",
    )
    parser.add_argument(
        "--user-config",
        default=str(Path.home() / ".config" / "spec-flow" / "models.json"),
        help="Path to global user models.json override",
    )
    parser.add_argument(
        "--default-models",
        default=str(Path(__file__).resolve().parent.parent / "references" / "models.json"),
        help="Path to built-in references/models.json",
    )
    parser.add_argument(
        "--format",
        default="json",
        choices=["json", "env", "text"],
        help="Output format",
    )
    args = parser.parse_args()

    data = load_json(Path(args.default_models))
    if not data:
        raise SystemExit(f"Missing default models file: {args.default_models}")

    if args.user_config:
        user_data = load_json(Path(args.user_config))
        if user_data:
            data = deep_merge(data, user_data)

    if args.repo_config:
        repo_cfg = load_json(Path(args.repo_config))
        models_override = repo_cfg.get("modelsOverride", {})
        if isinstance(models_override, dict) and models_override:
            data = deep_merge(data, models_override)

    provider = detect_provider(args.provider)
    providers = data.get("providers", {})
    if provider not in providers:
        valid = ", ".join(sorted(providers.keys()))
        raise SystemExit(f"Unknown provider '{provider}'. Valid providers: {valid}")

    tier = resolve_role_tier(data, args.role, args.level, args.retry)
    if tier == "skip":
        payload = {
            "role": args.role,
            "level": args.level,
            "provider": provider,
            "tier": "skip",
            "model": "skip",
            "effort": "none",
            "hint": "Skipped at this level",
        }
    else:
        tier_map = providers[provider].get(tier)
        if not isinstance(tier_map, dict):
            raise SystemExit(f"Tier '{tier}' not defined for provider '{provider}'")

        if provider == "antigravity":
            model = (
                tier_map.get("htmlBriefModel")
                if args.role == "html_brief" and tier_map.get("htmlBriefModel")
                else tier_map.get("subagentModel", "inherit")
            )
        else:
            model = tier_map.get("model", "sonnet")

        payload = {
            "role": args.role,
            "level": args.level,
            "provider": provider,
            "tier": tier,
            "model": model,
            "effort": tier_map.get("effort", "medium"),
            "hint": tier_map.get("hint", ""),
        }

    if args.format == "json":
        print(json.dumps(payload, indent=2))
    elif args.format == "env":
        print(
            "\n".join(
                [
                    f"MODEL_ROLE={shlex.quote(payload['role'])}",
                    f"MODEL_PROVIDER={shlex.quote(payload['provider'])}",
                    f"MODEL_TIER={shlex.quote(payload['tier'])}",
                    f"MODEL_NAME={shlex.quote(payload['model'])}",
                    f"MODEL_EFFORT={shlex.quote(payload['effort'])}",
                    f"MODEL_HINT={shlex.quote(payload['hint'])}",
                ]
            )
        )
    else:
        print(
            f"{payload['role']} [{payload['level']}] -> {payload['provider']} "
            f"tier={payload['tier']} model={payload['model']} effort={payload['effort']} "
            f"({payload['hint']})"
        )


if __name__ == "__main__":
    main()
