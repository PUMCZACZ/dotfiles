#!/usr/bin/env python3
"""Deterministic, provider-agnostic model router for spec-flow."""

import argparse
import json
import os
import shlex
import sys
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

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


SIZED_ROLES = ("developer",)


def raise_to(tier: str, floor: str) -> str:
    return tier if TIER_RANK.get(tier, 0) >= TIER_RANK.get(floor, 0) else floor


def interpret(value: Any) -> Dict[str, str]:
    """A pin is a tier name, a model name, or {"tier"?, "model"?, "effort"?}."""
    if isinstance(value, dict):
        out = {k: str(value[k]) for k in ("tier", "model", "effort") if value.get(k)}
    elif isinstance(value, str) and value.strip():
        value = value.strip()
        out = {"tier": value} if value in TIER_RANK else {"model": value}
    else:
        out = {}
    if "tier" in out and out["tier"] not in TIER_RANK:
        raise SystemExit(f"Unknown tier '{out['tier']}'. Valid tiers: {', '.join(t for t in TIER_RANK if t != 'skip')}")
    return out


def base_tier(data: Dict[str, Any], role: str, level: str, size: str) -> Tuple[str, str]:
    roles = data.get("roles", {})
    if role not in roles:
        valid = ", ".join(sorted(roles.keys()))
        raise SystemExit(f"Unknown role '{role}'. Valid roles: {valid}")
    role_cfg = roles[role]
    if isinstance(role_cfg, str):
        return role_cfg, "level"
    if size and role in SIZED_ROLES:
        sizes = data.get("sizes", {})
        if size not in sizes:
            raise SystemExit(f"Unknown size '{size}'. Valid sizes: {', '.join(sizes)}")
        return raise_to(sizes[size], data.get("sizeFloor", {}).get(level, "fast")), "size"
    return role_cfg.get(level, role_cfg.get("default", "balanced")), "level"


def resolve(
    data: Dict[str, Any], role: str, level: str, retry: bool, size: str = "", task: Optional[Dict[str, str]] = None
) -> Dict[str, str]:
    """Tier plus optional concrete model/effort. Precedence: retry > task > pin > size > level."""
    tier, source = base_tier(data, role, level, size)
    choice: Dict[str, str] = {}
    pin = interpret((data.get("pin") or {}).get(role))
    if pin:
        choice, source = pin, "pin"
    if task and role in SIZED_ROLES:
        choice, source = task, "task"
    tier = choice.get("tier", tier)
    role_cfg = data.get("roles", {}).get(role)
    if retry and isinstance(role_cfg, dict) and "retry2" in role_cfg:
        return {"tier": role_cfg["retry2"], "source": "retry"}

    if role == "reviewer":
        dev = resolve(data, "developer", level, retry=False, size=size, task=task)
        if TIER_RANK.get(tier, 0) < TIER_RANK.get(dev["tier"], 0) and not choice.get("model"):
            tier, source = dev["tier"], "developer floor"

    out = {"tier": tier, "source": source}
    out.update({k: v for k, v in choice.items() if k in ("model", "effort")})
    return out


def resolve_role_tier(data: Dict[str, Any], role: str, level: str, retry: bool, size: str = "") -> str:
    return resolve(data, role, level, retry, size)["tier"]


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
        "--size",
        default="",
        help="Task size (S, M, L, XL): picks the developer tier instead of the level",
    )
    parser.add_argument(
        "--tier",
        default="",
        help="Task override: a tier (fast, balanced, strong, max) or a model name; beats pin and size, not retry",
    )
    parser.add_argument(
        "--effort",
        default="",
        help="Task override for effort",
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

    task = None
    if args.tier or args.effort:
        task = interpret(args.tier) if args.tier else {}
        if args.effort:
            task["effort"] = args.effort
    choice = resolve(data, args.role, args.level, args.retry, args.size, task)
    tier = choice["tier"]
    if tier == "skip":
        payload = {
            "role": args.role,
            "level": args.level,
            "provider": provider,
            "tier": "skip",
            "model": "skip",
            "effort": "none",
            "hint": "Skipped at this level",
            "source": choice["source"],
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
        model = choice.get("model", model)
        effort = choice.get("effort", tier_map.get("effort", "medium"))
        pinned = "model" in choice or "effort" in choice
        payload = {
            "role": args.role,
            "level": args.level,
            "provider": provider,
            "tier": tier,
            "model": model,
            "effort": effort,
            "hint": f"{model} ({effort}), {choice['source']}" if pinned else tier_map.get("hint", ""),
            "source": choice["source"],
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
                    f"MODEL_SOURCE={shlex.quote(payload['source'])}",
                ]
            )
        )
    else:
        print(
            f"{payload['role']} [{payload['level']}] -> {payload['provider']} "
            f"tier={payload['tier']} model={payload['model']} effort={payload['effort']} "
            f"source={payload['source']} ({payload['hint']})"
        )


if __name__ == "__main__":
    main()
