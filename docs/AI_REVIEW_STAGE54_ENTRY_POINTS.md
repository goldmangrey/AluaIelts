# Reading and Listening inference entry points

Scope: repository source inspected for Stage 5.4, not a deployed-route inventory.

| Entry | Authentication and authorization | Secure reachability | Legacy compatibility |
| --- | --- | --- | --- |
| Worker `/api/reading/review`, `/api/listening/review` | Learner Bearer, bounded request, backend owner/completed-attempt checks | Official orchestration entry; saved/shared/claim/quota/ticket | Same URLs; old transport allowed only in LEGACY_COMPAT |
| FastAPI Reading/Listening attempt ai-review POST | Existing identity dependencies, ownership/completion/frozen verdict | Same orchestration even through generic public proxy | Legacy saved_review generator possible |
| Worker public Explain POST | Legacy Bearer + origin + backend context + isolate allowance | 410 before context/provider/ticket in both secure profiles | Direct generating path retained for staged old-backend compatibility; insecure |
| Worker internal `/api/internal/ai/{module}/infer` | Service HMAC, exact path/method/audience/raw bytes, ticket redemption | Only new-generation Worker path; degraded denies | Requires gateway flag and HMAC even in compatibility profile |
| FastAPI `/api/v1/internal/ai/inference/redeem-context` | Directional callback HMAC, claim/fence/deadline/source binding | Atomic one-time consumption, no provider itself | Same HMAC requirement; no learner auth fallback |
| Worker `/api/alua/[...path]` | Forwarded learner Bearer, fixed upstream, allowlisted forwarded headers | Internal paths explicitly denied; ordinary Review routes still backend-authorized | Same internal denial; no provider in proxy |
| ReadingAIReview / Listening AIReview `.explain` | Called with authenticated uid; saved/ownership checks | Secure profiles select signed path regardless of gateway flag inconsistencies | Can use legacy saved_review only in LEGACY_COMPAT with gateway off |
| Shared adapters `generate_claimed` | Exact current lease/key/fence, trusted source | Common signed transport; personal-only ineligible path also signed | Separate legacy infer helper may call public Explain |
| Legacy `_legacy_infer` and shared `infer` | Trusted backend helper, learner callback auth | Explicitly guarded against secure selection | Unsigned public Explain transport; not secured |
| Internal `generateReview`, `ai.generate`, `listeningInference` | Server-only helpers, not HTTP routes | New-generation reachable through internal handler after redemption | Legacy public Explain calls router helpers |
| Provider adapters / generic groq/cloudflare helpers | Server-only functions, configured provider credentials | No independent public Reading/Listening entry found | Existing helpers retained; not externally callable endpoints |

Browser Reading/Listening components call public Review/history APIs, not Explain.
The actual legitimate Explain caller is the gateway-off backend legacy generator.
No shim was added, so Explain -> Review -> Explain recursion does not exist.
Encoded/query/trailing-slash variants cannot bypass a route's profile gate; wrong
methods have no generating handler. Internal HMAC rejects method/path/query aliases.

Writing assessment and smart translation also call the shared provider router. Their
routes/tasks remain outside this hardening scope and were not retired or rerouted.
The helper named readingInference actually selects smart_translate; it is not an
alternate Reading Review task. Provider priority and task model lists were preserved.

Reproduce searches from repository root:

```sh
rg -n 'ai.generate|listeningInference|reading_review|listening_review' web/src
rg -n 'httpx.post|httpx.AsyncClient|/api/reading/explain|/api/listening/explain|/api/internal/ai' backend/app web/src
rg -n 'proxyAlua|saved_review|ReviewOrchestrator' backend/app web/src
```

Listening system prompts were compared byte-for-byte before extraction. Both routes
now import the canonical definition from `web/src/lib/ai/listening-prompt.ts`; the
internal historical import re-exports it. Legacy user instructions historically
include a longer Russian-language reminder; internal instructions are shorter. Those
intentional existing user-message differences remain unchanged. No prompt/cache
version or system-prompt bytes changed.

## Stage 5.4 file inventory

Existing files changed relative to the captured Stage 5.4 baseline:

- `backend/app/modules/practice/ai_gateway/admission.py`
- `backend/app/modules/practice/ai_gateway/personal.py`
- `backend/app/modules/practice/ai_gateway/router.py`
- `backend/app/modules/practice/ai_gateway/service.py`
- `backend/app/modules/practice/ai_gateway/transport.py`
- `backend/app/modules/practice/review_orchestrator.py`
- `backend/app/modules/practice/shared_adapters.py`
- `backend/app/modules/practice/shared_reviews.py`
- `backend/tests/test_secure_reviews.py`
- `backend/tests/test_shared_reviews.py`
- `web/scripts/test-ai-gateway.cjs`
- `web/scripts/test-secure-reviews.mjs`
- `web/src/lib/ai/internal/handler.ts`
- `web/src/lib/ai/internal/listening-prompt.ts`
- `backend/alembic/env.py`
- `backend/app/core/config.py`
- `backend/app/modules/listening/ai_review.py`
- `backend/app/modules/reading/ai_review.py`
- `web/src/app/api/listening/explain/route.ts`
- `web/src/app/api/listening/review/route.ts`
- `web/src/app/api/reading/explain/route.ts`
- `web/src/app/api/reading/review/route.ts`
- `web/src/features/listening/ai-explanation.tsx`
- `web/src/features/reading/ai/explanation.tsx`
- `web/src/lib/api/deadlines.ts`
- `web/src/lib/api/proxy.ts`
- `web/tests/ai-orchestrator.spec.ts`
- `web/tests/reading-ai-contracts.spec.ts`
- `web/tests/smart-translate-contracts.spec.ts`

New files:

- `backend/alembic/versions/20261121_0015_ai_review_budget.py`
- `backend/app/modules/practice/ai_gateway/budget.py`
- `backend/app/modules/practice/ai_gateway/diagnostics.py`
- `backend/app/modules/practice/ai_gateway/policy.py`
- `backend/tests/test_secure_cutover.py`
- `docs/AI_REVIEW_STAGE54_ENTRY_POINTS.md`
- `docs/AI_REVIEW_STAGE6_RUNBOOK.md`
- `web/src/lib/ai/listening-prompt.ts`
- `web/src/lib/ai/release-policy.ts`
