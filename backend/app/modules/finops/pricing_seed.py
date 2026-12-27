"""Idempotent AI model pricing registry loader (Stage R2.1).

Only verified official published rates are populated; unconfirmed or
variable/neuron-billed rates remain explicitly NULL (never fabricated).
Defaults to dry_run=True and is never executed automatically in production.
"""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import text

from app.db.database import Database, get_database

EFFECTIVE_FROM = datetime(2026, 12, 1, 0, 0, 0, tzinfo=UTC)

# Exact production model IDs from web/src/lib/ai/tasks.ts
PRICING_CATALOG: list[dict] = [
    {
        "provider": "groq",
        "model": "openai/gpt-oss-120b",
        "pricing_version": "groq-2026-12-official",
        "input_per_1m_usd": Decimal("0.150000"),
        "cached_input_per_1m_usd": None,
        "output_per_1m_usd": Decimal("0.600000"),
        "billing_unit": "token",
        "is_free_tier": False,
        "pricing_source": "https://groq.com/pricing/",
    },
    {
        "provider": "cloudflare",
        "model": "@cf/google/gemma-4-26b-a4b-it",
        "pricing_version": "cf-workers-ai-2026-12-neurons-unconfirmed",
        # Cloudflare bills in Neurons (not generic USD/1M tokens); left NULL until confirmed.
        "input_per_1m_usd": None,
        "cached_input_per_1m_usd": None,
        "output_per_1m_usd": None,
        "billing_unit": "neuron",
        "is_free_tier": True,
        "pricing_source": "https://developers.cloudflare.com/workers-ai/platform/pricing/",
    },
    {
        "provider": "gemini",
        "model": "gemini-3.5-flash-lite",
        "pricing_version": "gemini-2026-12-unconfirmed",
        # Left NULL pending official published SKU confirmation on billing console.
        "input_per_1m_usd": None,
        "cached_input_per_1m_usd": None,
        "output_per_1m_usd": None,
        "billing_unit": "token",
        "is_free_tier": True,
        "pricing_source": "https://ai.google.dev/gemini-api/docs/pricing",
    },
    {
        "provider": "openrouter",
        "model": "google/gemma-4-26b-a4b-it:free",
        "pricing_version": "openrouter-2026-12-free-enforced",
        # Adapter strictly enforces max_price: { prompt: 0, completion: 0 } against live catalog.
        "input_per_1m_usd": Decimal("0.000000"),
        "cached_input_per_1m_usd": Decimal("0.000000"),
        "output_per_1m_usd": Decimal("0.000000"),
        "billing_unit": "token",
        "is_free_tier": True,
        "pricing_source": "https://openrouter.ai/api/v1/models",
    },
]


def seed_pricing(db: Database, *, dry_run: bool = True) -> dict[str, int | bool]:
    now = datetime.now(UTC)
    if dry_run:
        return {"dry_run": True, "catalog_entries": len(PRICING_CATALOG), "inserted": 0}
    inserted = 0
    with db.session() as session:
        for entry in PRICING_CATALOG:
            res = session.execute(
                text("""
                    INSERT INTO ai_model_pricing (
                        provider, model, pricing_version, currency,
                        input_per_1m_usd, cached_input_per_1m_usd, output_per_1m_usd,
                        billing_unit, is_free_tier, pricing_source,
                        effective_from, created_at
                    ) VALUES (
                        :provider, :model, :pricing_version, 'USD',
                        :input_per_1m_usd, :cached_input_per_1m_usd, :output_per_1m_usd,
                        :billing_unit, :is_free_tier, :pricing_source,
                        :effective_from, :created_at
                    )
                    ON CONFLICT (provider, model, pricing_version) DO NOTHING
                """),
                entry | {"effective_from": EFFECTIVE_FROM, "created_at": now},
            )
            inserted += int(res.rowcount or 0)
    return {"dry_run": False, "catalog_entries": len(PRICING_CATALOG), "inserted": inserted}


def _main() -> None:
    parser = argparse.ArgumentParser(description="Seed official AI model pricing idempotently.")
    parser.add_argument("--apply", action="store_true", help="Insert missing rows (default dry-run).")
    args = parser.parse_args()
    print(seed_pricing(get_database(), dry_run=not args.apply))


if __name__ == "__main__":
    _main()
