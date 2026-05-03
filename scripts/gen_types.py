#!/usr/bin/env python3
"""
Generate frontend/src/types/generated.ts from Pydantic schemas.

Usage:
  python scripts/gen_types.py          # regenerate in-place
  python scripts/gen_types.py --check  # exit 1 if output would change
"""

import argparse
import json
import subprocess
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = REPO_ROOT / "backend"
FRONTEND_DIR = REPO_ROOT / "frontend"
OUTPUT_FILE = FRONTEND_DIR / "src" / "types" / "generated.ts"

sys.path.insert(0, str(BACKEND_DIR))

# ---------------------------------------------------------------------------
# Imports (after sys.path is set up)
# ---------------------------------------------------------------------------

from pydantic import TypeAdapter  # noqa: E402

from app.schemas.card import Card, CardResult, ImageUris  # noqa: E402
from app.schemas.filters import CardType, Color, FilterState, Format  # noqa: E402
from app.schemas.history import SearchResultItem, SearchSessionSummary  # noqa: E402
from app.schemas.search import EvalStats, SearchSession  # noqa: E402
from app.schemas.usage import LoopUsage, ModelUsageSummary, SearchUsage, StageUsage, UsageSummary, WindowUsage  # noqa: E402
from app.schemas.websocket import (  # noqa: E402
    CancelMessage,
    ClientMessage,
    ServerMessage,
    StartSearchMessage,
)

# ---------------------------------------------------------------------------
# Types to generate
# ---------------------------------------------------------------------------

# ServerMessage and ClientMessage are Annotated union aliases. Listing them
# causes all 11/2 variant classes to appear in $defs automatically via
# Pydantic's discriminated-union schema — no need to list each variant here.
TOP_LEVEL_TYPES: dict[str, type] = {
    "ServerMessage": ServerMessage,
    "ClientMessage": ClientMessage,
    "StartSearchMessage": StartSearchMessage,
    "CancelMessage": CancelMessage,
    "FilterState": FilterState,
    "Color": Color,
    "Format": Format,
    "CardType": CardType,
    "Card": Card,
    "CardResult": CardResult,
    "ImageUris": ImageUris,
    "EvalStats": EvalStats,
    "SearchSession": SearchSession,
    "SearchSessionSummary": SearchSessionSummary,
    "SearchResultItem": SearchResultItem,
    "StageUsage": StageUsage,
    "LoopUsage": LoopUsage,
    "ModelUsageSummary": ModelUsageSummary,
    "SearchUsage": SearchUsage,
    "WindowUsage": WindowUsage,
    "UsageSummary": UsageSummary,
}

BANNER = """\
/* AUTO-GENERATED — do not edit by hand.
 * Run `just gen-types` to regenerate.
 * Source of truth: backend/app/schemas/
 */
"""

# ---------------------------------------------------------------------------
# Schema building
# ---------------------------------------------------------------------------


def _clean(node: object) -> object:
    """Recursively post-process a Pydantic JSON Schema node before json2ts.

    Three transforms applied:
    1. Strip ``title`` fields — Pydantic emits a title on every property
       (e.g. ``"title": "Max Loops"``), which causes json2ts to generate a
       named type alias (``type MaxLoops = number``) for every primitive.
       Removing titles keeps the output clean.
    2. Add ``additionalProperties: false`` to every object node — without it,
       json2ts adds ``[k: string]: unknown`` to every interface.
    3. Promote ``const`` (discriminator) fields into ``required`` — Pydantic
       omits fields that have defaults from ``required``, but the ``type``
       discriminator must be required for TypeScript switch-narrowing to work.
    """
    if isinstance(node, list):
        return [_clean(item) for item in node]
    if not isinstance(node, dict):
        return node

    cleaned: dict = {}
    for k, v in node.items():
        if k == "title":
            continue
        cleaned[k] = _clean(v)

    if cleaned.get("type") == "object":
        if "additionalProperties" not in cleaned:
            cleaned["additionalProperties"] = False
        props: dict = cleaned.get("properties", {})
        if props:
            required: list[str] = list(cleaned.get("required", []))
            for prop_name, prop_schema in props.items():
                if isinstance(prop_schema, dict) and "const" in prop_schema:
                    if prop_name not in required:
                        required.append(prop_name)
            cleaned["required"] = required

    return cleaned


def build_combined_schema() -> dict:
    all_defs: dict = {}
    for name, typ in TOP_LEVEL_TYPES.items():
        schema = TypeAdapter(typ).json_schema(mode="serialization")
        nested = schema.pop("$defs", {})
        all_defs.update(nested)
        all_defs[name] = schema
    combined = {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "$defs": all_defs,
    }
    return _clean(combined)  # type: ignore[return-value]


# ---------------------------------------------------------------------------
# Code generation
# ---------------------------------------------------------------------------


def run_json2ts(schema: dict) -> str:
    schema_bytes = json.dumps(schema, indent=2).encode()

    # On Windows, pnpm is a .cmd file and needs shell=True to resolve via PATH.
    use_shell = sys.platform == "win32"

    result = subprocess.run(
        [
            "pnpm",
            "exec",
            "json2ts",
            "--unreachableDefinitions",
            "--ignoreMinAndMaxItems",
        ],
        input=schema_bytes,
        capture_output=True,
        cwd=str(FRONTEND_DIR),
        shell=use_shell,
        check=False,
    )
    if result.returncode != 0:
        print(result.stderr.decode(errors="replace"), file=sys.stderr)
        sys.exit(result.returncode)

    return BANNER + result.stdout.decode()


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate frontend/src/types/generated.ts from Pydantic schemas."
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Exit 1 if generated.ts would change rather than writing.",
    )
    args = parser.parse_args()

    schema = build_combined_schema()
    generated = run_json2ts(schema)

    if args.check:
        existing = OUTPUT_FILE.read_text(encoding="utf-8") if OUTPUT_FILE.exists() else ""
        if existing != generated:
            print(
                "ERROR: frontend/src/types/generated.ts is out of date.\n"
                "Run `just gen-types` and stage the updated file.",
                file=sys.stderr,
            )
            sys.exit(1)
        print("frontend/src/types/generated.ts is up to date.")
    else:
        OUTPUT_FILE.write_text(generated, encoding="utf-8")
        print(f"Written: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
