# Marketplace and market-signal source survey

Date: 2026-01-01
Branch: `arena/db83f7cc-aurex` (base `7df0f8c`)
Status: research only. No implementation, no live target scan, no paid service, no credential use, no access-control bypass, no remote publication.

Scope of the survey: find reusable open-source GitHub projects for (a) monitoring items on online
marketplaces, and (b) detecting market, stock, price or buy signals; rank them by fitness for AUREX;
inspect licences, architecture, dependencies, advisories and tests; identify adaptable patterns and
a viable source selection.

Governing documents read before the survey: ADR-0002 (third-party reuse, dependency review,
isolation, evidence), ADR-0005 (capability development), ADR-0006 (authenticated web), ADR-0016
(evidence-driven execution), `docs/browser-fixture.md`, `docs/blueprint-continuation.md` (P4 sequence).

---

## 1. Verdict

1. **Two projects are worth adapting code from, and neither is worth depending on.**
   `manishgupta412/python-price-drop-alerts` supplies the cleanest observation/extraction/rule/state
   boundaries. `YarSav1/listing-monitor` supplies the best marketplace-monitor integration pattern
   (fixed source adapters, pure filters, durable dedup, first-run baselining, isolated source failure).
2. **`dgtlmoon/changedetection.io` is the strongest standalone platform** if AUREX wants a
   self-hosted monitoring service rather than a library. It is heavyweight, ships 70 repository
   advisories, and defaults `PLAYWRIGHT_BYPASS_CSP` to `true`. It would need independent qualification.
3. **The first source should be the Etsy Open API v3.** Endpoint and authentication are now confirmed
   from official documentation (§5.1). eBay Browse is second and conditional on licensing. RSSHub's
   Mercari route is a real but conditional marketplace feed. Facebook Marketplace is not
   production-selectable.
4. **A "buy signal" is not implementable against Etsy.** Open API v3 has no cart, checkout or purchase
   operation (§5.1). AUREX can observe and score; the consequential action stays outside the API and
   behind owner approval.
5. **AUREX has three concrete gaps** this survey exposes (§9). The most important is that
   `core.parse_leads` validates only "open labelled issue" — it does not detect archived repositories or
   competing pull requests, which is exactly the stale-opportunity class that `bounty-check` covers.
6. **Provenance gap:** `/home/user/AUREX` has no root `LICENSE` file. Nothing upstream may be copied into
   `src/` until project licensing is established and upstream licence/NOTICE/attribution records exist.

---

## 2. Method and evidence discipline

- 18 repositories cloned read-only into `/tmp/survey`. No candidate was cloned into the AUREX repository.
- Licences, activity, stars and advisory counts were taken from the GitHub API, not from README claims.
- Security advisories were read from `GET /repos/{repo}/security-advisories`; where a list was summarised
  in a first pass, it was re-queried exactly so patched ranges were visible.
- Test suites were executed where the environment allowed, in an isolated `/tmp/venv-pda` Python 3.11
  environment. Only `/usr/bin/python3.11` exists in this sandbox; no Python 3.12 binary is installed.
- README and blog claims were treated as leads, not as findings. Several were contradicted by the code
  (see `price-parser` in §8.3 and `PLAYWRIGHT_BYPASS_CSP` in §6.3).
- Nothing was fetched from a marketplace, a stock exchange or a price endpoint. No target was scanned.

---

## 3. Track A — Marketplace item monitoring, ranked by AUREX fitness

| # | Repository | Licence | ★ | Last push | Verdict |
|---|---|---|---|---|---|
| 1 | `YarSav1/listing-monitor` | MIT | 0 | 2026-10-03 | **Pattern donor.** Best integration shape; too small to depend on |
| 2 | `manishgupta412/python-price-drop-alerts` | MIT | 10 | 2026-10-23 | **Adapt directly.** Cleanest typed core |
| 3 | `dgtlmoon/changedetection.io` | Apache-2.0 | 36,796 | 2027-01-01 | **Optional standalone platform.** Heavy; needs qualification |
| 4 | `DIYgod/RSSHub` | AGPL-3.0 | 47,900 | 2027-01-01 | **Conditional.** Real Mercari route; copyleft + weight |
| 5 | `unclecode/crawl4ai` | Apache-2.0 | 89,655 | 2026-12-25 | **Conditional.** Good extractor; large browser stack |
| 6 | `2scraper/facebook-marketplace-scraper` | MIT | 8 | 2026-12-02 | **Reference only.** Parser/diff pattern; terms + anti-bot excluded |
| 7 | `ushetazhr/deal-hunter-bot` | MIT | 0 | 2026-12-13 | **Reference only.** Credentialed-browser and auth-wall pattern |
| 8 | `nikosklms/FareBot` | MIT | 58 | 2026-12-22 | **Reference only.** Baseline/scoring/test pattern (flights, not items) |
| 9 | `huginn/huginn` | MIT | 50,964 | 2027-01-01 | **Reference only.** Mature agent/event model; Ruby runtime mismatch |
| 10 | `caronc/apprise` | BSD-2-Clause | 18,340 | 2026-12-31 | **Optional notification dep.** Not a source |
| 11 | `duyet/pricetrack` | MIT | 140 | 2026-12-25 | **Defer.** JavaScript/Firebase architecture |
| 12 | `JustSxm/Deals-Scraper` | MIT | 111 | 2024-04-29 | **Reject.** Extraction pattern only; stale |

### 3.1 `YarSav1/listing-monitor` — best marketplace integration pattern (MIT)

This is the only surveyed project whose *architecture* matches the way AUREX already separates
capability, adapter and evidence. Its `listing_monitor/sources.py` defines one adapter per source
shape — `CssSource`, `BrowserSource`, `EbayApiSource` — behind a common `search(query) -> list[Listing]`
contract, and `build_source(config)` dispatches on an explicit `type` discriminator. `filters.py` holds
pure include/exclude/price rules with no I/O. `store.py` keeps per-source/per-query SQLite
deduplication, so a re-run does not re-alert on the same listing. `__main__.py` baselines the first run
(suppresses alerts for pre-existing listings) and isolates per-source failures so one dead source does
not abort the sweep.

Its `EbayApiSource` is the concrete reference for a marketplace API adapter: application-only
`client_credentials` OAuth against `https://api.ebay.com/identity/v1/oauth2/token` with scope
`https://api.ebay.com/oauth/api_scope`, cached token with a 60-second expiry skew, then
`GET https://api.ebay.com/buy/browse/v1/item_summary/search` with `X-EBAY-C-MARKETPLACE-ID`. The source
comment is the right posture for AUREX: *"eBay pages reject scripted requests, the official API does not."*

11 of its tests pass locally. It has no releases, no stars and a single maintainer, so treat it as a
pattern to reimplement rather than a dependency to vendor.

### 3.2 `manishgupta412/python-price-drop-alerts` — cleanest code to adapt (MIT)

The reusable core is about 1,004 lines across `models.py`, `rules.py`, `state.py`, `extract.py`,
`fetch.py`, `parse_price.py` and `history.py`. Three properties make it the best donor:

- **The delivery seam is already a protocol.** `mailer.py` defines a `Mailer` Protocol and a
  `MailtrapMailer` implementation, with `import mailtrap` deferred inside the method body. AUREX replaces
  the implementation with its own adapter and the core is untouched.
- **State discipline is already correct.** `state.py` writes via a temporary file and an atomic replace;
  `ItemState.last_checked` is deliberately *not* bumped on unchanged runs so `state.json` stays
  byte-identical. Prices are stored as `Decimal` and normalised through a `money()` helper so `199`,
  `199.0` and `199.00` collapse to one representation.
- **Price parsing is explicit rather than heuristic.** `parse_price.py` handles currency symbols,
  thousands separators and decimal marks deliberately, which is exactly the behaviour `price-parser`
  gets wrong (§8.3).

Its `fetch.py` uses bounded HTTP, `extract.py` reads JSON-LD and CSS, and `rules.py` is a pure
price/stock rule layer. 113 non-web tests pass. The project declares Python >= 3.12, so it cannot be
installed or fully collected on the Python 3.11 available here; its web views also fail collection on an
f-string containing a backslash. Neither defect touches the modules AUREX would adapt, but they mean the
upstream suite is not directly runnable in this environment.

### 3.3 `dgtlmoon/changedetection.io` — strongest standalone platform (Apache-2.0)

Release `0.71.5` (2026-12-22). Self-hostable via Docker, exposes REST and MCP surfaces, and offers a
public Pluggy plugin API (`changedetectionio/plugin_api.py`, version `0.12.0`) whose documented contract
is that plugin errors are logged and isolated from checks — the same failure-isolation property AUREX
needs. It supports CSS/XPath/JSONPath filters, JSON Logic rules, scheduled checks, a restock/price
processor with single-product state, and a pure-Python extractor for JSON-LD and OpenGraph that does not
require lxml. Its SSRF guard (`changedetectionio/validate_url.py`) blocks private, loopback, link-local
and reserved addresses with an explicit `ALLOW_IANA_PRIVATE_HOSTS` allowlist — a pattern worth copying
verbatim in spirit for AUREX's own destination policy.

Three qualifications are mandatory before AUREX could adopt it:

1. **Python floor.** `setup.py` declares `python_requires=">= 3.12"` while the PyPI metadata for `0.71.5`
   declares `>=3.11`. That conflict must be resolved against the actual image before it enters a
   dependency list.
2. **Advisory load.** 70 repository advisories covering XSS, SSRF, path traversal, CSRF, ReDoS, session
   and dependency issues. The listed fixes top out at `0.71.4` and the clone is `0.71.5`; no
   first-vulnerability entry in the list is unpatched.
3. **Unsafe default.** `changedetectionio/content_fetchers/base.py:get_playwright_bypass_csp()` returns
   `True` by default, and `playwright.py` / `puppeteer.py` pass `bypass_csp` straight into the browser
   context. Under ADR-0006 this default must not be inherited.

The reusable pieces are small and separable. `processors/restock_diff/filtered_price.py` is 85 lines and
imports standalone (verified locally): it distinguishes currency-bearing amounts from bare numbers and
raises `MoreThanOnePriceInFilteredText` rather than guessing when the input is ambiguous — verified
locally with `'was $59.99 now $45.23' -> MoreThanOnePriceInFilteredText` and
`'Mondayprice$45.23 only' -> (45.23, '$')`. The neighbouring `pure_python_extractor.py` (290 lines)
depends on `loguru` and `processors/restock_diff/processor.py` (738 lines) couples `extruct` and
`jsonpath_ng` to the changedetection `Watch` model, so neither imports cleanly outside the project.
Reimplementing changedetection's small price behaviour is safer than importing its coupled restock module.

Test depth is genuinely strong — 189 test files and roughly 1,076 test functions.

### 3.4 `DIYgod/RSSHub` — a real but conditional marketplace feed (AGPL-3.0)

RSSHub has **no Facebook Marketplace route**, but it does have a confirmed Mercari search route at
`lib/routes/mercari/search.ts`, with a JP implementation and documentation referencing the TW site. It is
the only surveyed project that turns a marketplace into a permitted feed surface. Seven repository
advisories exist, with no unpatched first-vulnerability entries.

Three blockers: AGPL-3.0 means it cannot be linked into AUREX's process without obligations, so it would
have to run as an isolated process behind a local HTTP boundary; the dependency-boundary review is not
finished; and the route's output still needs validation before AUREX would treat it as evidence.

### 3.5 `unclecode/crawl4ai` — conditional extraction framework (Apache-2.0)

`JsonCssExtractionStrategy` gives schema-driven CSS extraction with declared fields, which is closer to
AUREX's typed-observation model than ad-hoc regex scraping. It also has anti-bot detection and
server-mode egress controls.

Two cautions. Its robots checking **defaults to `false`**, so AUREX must explicitly enforce
destination rules and must not treat optional stealth or anti-bot facilities as access permission.
`JsonCssExtractionStrategy` needs BeautifulSoup/lxml and a wider dependency stack than AUREX currently
carries. 42 repository advisories exist (viewport, shared-cache, resource-exhaustion, iframe, TLS,
request-size, hook-isolation), with no unpatched first-vulnerability entries. The browser installation
and runtime footprint were source-inspected but not benchmarked in AUREX.

### 3.6 `2scraper/facebook-marketplace-scraper` — parser and diff reference (MIT)

This is the most complete logged-out Facebook Marketplace collector surveyed: complete/partial metadata
reporting rather than silent truncation, pagination, price diffing between runs, and a clean output
schema. Its `diff_runs.py` is a 225-line standard-library-only utility that indexes runs by `sku`,
computes added/missing/changed sets, and validates field names against a fixed `MONITOR_FIELDS` tuple
— that module is reusable in concept and is the cleanest diffing code in the survey.

31 tests pass, 4 skipped. The page-flow and listing parser remain Facebook-specific. Its robots and
terms concerns, plus its proxy, CAPTCHA, 2Captcha and paid-browser paths, stay outside AUREX.

### 3.7 `ushetazhr/deal-hunter-bot` — credentialed-browser reference (MIT)

`scrapers/browser_manager.py` contains the strongest auth-wall detection in the survey: it flags a wall
from the URL, the page title, the presence of password fields and imperative login prompts, while
avoiding false positives from a lone login link. The bot also handles `AUTH_EXPIRED` explicitly, keeps
SQLite deduplication, applies price filters and sends silent hourly alerts.

This is the reference for ADR-0006 behaviour — challenge or expiry is an owner-intervention state, never
something to work around. Its local-login workflow stays conditional on owner enrolment.

### 3.8 `nikosklms/FareBot` — baseline and scoring reference (MIT)

`services/explore_engine.py` computes a midpoint typical-price baseline and a percentage-discount score.
`providers/factory.py` provides a provider abstraction with an environment-variable-selected
implementation and explicit `*_API_KEY` requirements. Its 448 test functions include an offline
fake-provider harness and live tests excluded behind `@pytest.mark.live`. The abstraction adapts; the
flight-specific model does not.

### 3.9 `huginn/huginn` — agent and event model reference (MIT, Ruby)

`WebsiteAgent` scrapes HTML/XML/JSON/text, supports CSS and XPath selectors, RFC 9535 JSONPath, and the
`all` / `on_change` / `merge` event modes. The source/agent/event architecture is the closest published
analogue to what AUREX is trying to build, but it is a Ruby runtime and a separate platform, not a
library AUREX would adopt.

### 3.10 `caronc/apprise` — notification layer (BSD-2-Clause)

The correct repository is `caronc/apprise` (18,340 stars, pushed 2026-12-31, PyPI `2.5.0`,
BSD-2-Clause). The earlier `apprise/apprise` and `carlosqs/apprise` paths 404 and must not be retried.
Apprise is a plausible optional dependency for alert delivery; it is not a data source.

---

## 4. Track B — Market, stock, price and buy signals, ranked by AUREX fitness

| # | Repository | Licence | ★ | Last push | Verdict |
|---|---|---|---|---|---|
| 1 | `dgtlmoon/changedetection.io` (restock/price) | Apache-2.0 | 36,796 | 2027-01-01 | Bridges both tracks; same caveats as §3.3 |
| 2 | `maxgfr/crible` | MIT | 13 | 2026-12-28 | **Adapt pattern.** Local-first fundamental screening, no API key |
| 3 | `naimkatiman/tradeclaw` | MIT | 47 | 2027-01-01 | **Adapt pattern.** Auditable ledger and signal audits |
| 4 | `usernam3/shopify-app-store-scraper` | MIT | 85 | 2026-03-13 | Reference for a dataset-shaped official marketplace |
| 5 | `openbb-finance/OpenBB` | Apache-2.0 | — | active | **Reject for now.** Scope far exceeds the task |
| 6 | `Marketscrape/marketscrape-web` | MIT | 47 | 2024-10-23 | **Reject.** Stale; AI-scraper positioning |

**`maxgfr/crible`** is a local-first fundamental screener that needs no API key and keeps traceable source
data alongside its screening output. That combination — no credential, reproducible inputs — is exactly
what AUREX's evidence model wants. It screens stocks, not marketplace items, so it is a pattern source
for the signal layer rather than a source adapter.

**`naimkatiman/tradeclaw`** is a self-hostable trading-research terminal built on an inspectable
PostgreSQL ledger with signal audits and transparent outcome reporting. Its value to AUREX is the
auditability of the signal record: every signal is linked to the observation that produced it and to the
outcome, with observed demand kept separate from estimates — the same separation `assessment.py` and
`venture_feasibility.py` enforce.

**`usernam3/shopify-app-store-scraper`** is interesting for a different reason: it scrapes the Shopify
App Store, a marketplace with structured output, and it does so through Scrapy `contracts`/`pipelines`
with explicit Docker packaging. It is a dataset builder rather than a monitor, but it shows a disciplined
contract-and-pipeline layout for a marketplace whose terms permit it.

**`openbb-finance/OpenBB`** was confirmed Apache-2.0 at the licence text level. Its scope — a full
financial-analysis platform — is disproportionate to the task and would add a very large dependency
surface to a system that currently has none of that weight.

---

## 5. Recommended source selection

### 5.1 First choice — Etsy Open API v3

Authentication is now confirmed from official documentation rather than secondary blogs:

- Every v3 request must carry `x-api-key: <keystring>:<shared_secret>`. The bare-keystring format was
  rejected from **9 February 2026** (Etsy developer documentation, "Request Standards"; `etsy/open-api`
  discussions #1521, #1529, #1531). A wrong header surfaces as a 401/403 that looks like a token
  problem.
- Public active-listing search is `GET https://api.etsy.com/v3/application/listings/active`
  (operation `findAllListingsActive`), and needs **only the API key — no OAuth token**. `api.etsy.com`
  and `openapi.etsy.com` are equivalent hosts.
- Query parameters: `keywords`, `limit` (max 100), `offset`, `sort_on` (`score`, `created`, `price`,
  `updated`), `sort_order`, `min_price`, `max_price`, `taxonomy_id`, `shop_location`, `buyer_country`.
  The response is `{"count": …, "results": [...]}`, and each result carries `listing_id`, `title`, `url`,
  `price.amount`, `price.divisor`, `price.currency_code`.
- `GET https://api.etsy.com/v3/application/openapi-ping` needs no OAuth scope and is the correct
  credential self-test — it returns the `application_id`.
- Scoped endpoints need OAuth 2.0 Authorization Code **with PKCE (S256)**, which Etsy requires on every
  authorization flow. `listings_r` reads inactive/expired listings; `listings_w` and `listings_d` are
  separate write scopes. Access tokens last 1 hour; refresh tokens 90 days and rotate on use.
- Rate limits apply **per API key**, with a per-second limit and a rolling 24-hour limit (documentation
  shows 150/s and 100,000/day as examples). Responses carry `x-limit-per-second`, `x-limit-per-day` and
  `x-remaining-today`; exceeding a limit returns HTTP 429 with `retry-after`.
- Approval is not instant. A Seller App (own shop) is typically approved in minutes. A Personal App
  (tools for others, personal access up to 5 shops) requires deeper review, and Commercial Access
  requires a separate manual review with no published timeline.
- Terms: the API Terms of Use require approval of an application's purpose, forbid automated systems
  that scrape the Etsy site or its data absent written authorization, and require the notice
  *"This application uses the Etsy API but is not endorsed or certified by Etsy, Inc."*
- **Open API v3 has no cart, checkout or purchase operation.** AUREX can search and observe; it cannot
  transact. Any buy action must remain owner-mediated and outside the API.

Fit assessment: official API, structured JSON, documented pagination and price fields, an unauthenticated
probe endpoint, explicit rate-limit headers, and a stated path to approval. It is the only candidate that
satisfies "official APIs first" from `docs/blueprint-continuation.md` without a licence, robots or
terms dispute. The open questions are now narrowed to: does AUREX's intended use qualify for Personal
App or Commercial Access review, and does the owner's commercial intent conflict with the analytics
restriction in §5 of the API Terms.

### 5.2 Second choice — eBay Browse API (conditional)

`GET /buy/browse/v1/item_summary/search` with application-only `client_credentials` OAuth, as
implemented in `listing-monitor`. Official limits are 5,000 Browse calls per day and 5,000 `getItems`
calls per day. The Browse API is sufficient for observation. Buy APIs — which would be needed to
transact — carry an additional-licence requirement, so checkout is out of scope and AUREX should not
plan around it.

### 5.3 Conditional — Mercari via RSSHub

A genuine marketplace feed, but AGPL-3.0 forces process isolation, and the dependency boundary has not
been reviewed. Mercari's own terms and the reliability of the route are unverified. Keep behind the same
isolation posture as any other conditional source.

### 5.4 Not production-selectable — Facebook Marketplace

`2scraper/facebook-marketplace-scraper` demonstrates that logged-out collection is technically possible,
but the robots and terms concerns are unresolved, and the project's own capability set (proxies,
CAPTCHA solving, paid browsers) is outside AUREX's permitted-access boundary. It remains a parser and
diff reference, nothing more.

### 5.5 Excluded — Mercari direct, and other unapproved marketplaces

No official public Mercari API was found, so direct collection is excluded. No marketplace was scanned
live to test any of these conclusions.

---

## 6. Reusable patterns worth adopting

### 6.1 Adapter contract

Reuse the shape of `src/aurex/targeted_issue_source.py` and `src/aurex/targeted_research.py`: one typed
adapter per source shape, selected by an explicit discriminator, returning a normalised typed
observation with the provider identifier, the canonical URL and a content digest. Every adapter must
bind its own destination, timeout, retry budget and response-size cap — never inherit them from a
configurable runtime value.

### 6.2 Observation is separate from evaluation

`listing-monitor`'s split — source adapters emit `Listing` records, `filters.py` evaluates pure rules
over them — matches AUREX's existing separation between `targeted_research.py` (normalisation) and
`assessment.py` (advisory evaluation). Keep it. A price-drop rule must be a pure function of
(observation, previous observation, explicit assumptions).

### 6.3 Durable state and first-run baselining

Adopt `listing-monitor`'s first-run baseline suppression (do not alert on pre-existing listings) and
`python-price-drop-alerts`' atomic state write with a byte-identical-on-unchanged guarantee. Store
per-source, per-query dedup keys, not just per-listing keys, so a changed query does not inherit the
previous query's suppression.

### 6.4 Failure isolation and challenge handling

Adopt `listing-monitor`'s per-source failure isolation and changedetection's documented plugin-error
isolation. Combine with `deal-hunter-bot`'s auth-wall detection so a challenge, 401/403 or login wall
becomes an explicit **owner-intervention** state in the receipt — never a retry with a different tactic.

### 6.5 Freshness as a first-class concept

`bounty-check` validates that a lead is still claimable: the issue is open, the repository is not
archived or stale, and no competing pull request exists. The marketplace analogue is that a listing may
have been sold, removed, re-priced or have an offer accepted since observation. Any opportunity
evaluation must re-check freshness at evaluation time and reject stale opportunities *before* they reach
assessment.

### 6.6 Notification

`caronc/apprise` (BSD-2-Clause) is the mature, actively maintained notification library, and
changedetection.io's custom Apprise integration is a working reference. Delivery is a separate concern
from observation and should be an adapter with its own capability entry.

---

## 7. AUREX integration boundaries

### 7.1 Pipeline shape

```
discovery  ->  observation  ->  deterministic evaluation  ->  opportunity validation  ->  consequential action
   (advisory)     (typed)          (pure functions)             (freshness/rejection)        (owner-approved)
```

- **Observation** is the only stage that touches a network. It emits redacted structured observations
  with a content digest, a source identifier and a capture timestamp.
- **Evaluation** is pure. It compares the observation against stored prior state using explicit rules.
- **Opportunity validation** rejects stale, sold, removed or re-priced listings.
- **Consequential action** is a separate capability with separate authority. The survey found no
  marketplace API in scope that would permit AUREX to buy, and none should be sought.

### 7.2 Capability registry

`src/aurex/capabilities.py` currently registers only `research.github_bounties` / `scan` version `1.0.3`,
bound to a fixed endpoint, query and limits, with source-digest health checks and independently signed
deployment verification. A marketplace adapter requires a **new immutable capability** — for example
`research.marketplace_listings` / `observe` — with its own fixed destination policy, fixed query
parameters, fixed rate-limit budget, receipts, and the same independent qualification. It must not be
registered for execution until P4.2 evidence exists.

### 7.3 Assessment semantics must be preserved

`assessment.py` and `venture_feasibility.py` require exact evidence and explicit assumptions, return
`executable=False`, and never claim actual profit. A price-drop observation is a **hypothesis**. Turning
it into an opportunity requires explicit assumptions about acquisition cost, shipping, fees, condition,
resale probability and time-to-sale — each recorded as an assumption, not inferred. `venture_primary.py`
then ranks candidates as it does today.

### 7.4 Target-language constraint

AUREX currently has no Playwright or Selenium in its environment, and `docs/browser-fixture.md` is
explicitly a synthetic boundary that does not grant platform access. Any browser-based source therefore
requires the approved-runtime work that document describes: isolated temporary profile, restricted
egress, bounded process tree, measured startup and RAM, and cleanup including forced interruption. The
official-API path (Etsy first) avoids that requirement entirely and should be preferred.

---

## 8. Licensing, terms and provenance

### 8.1 Compatible licences for reuse

MIT (`listing-monitor`, `python-price-drop-alerts`, `bounty-check`, `deal-hunter-bot`,
`2scraper/facebook-marketplace-scraper`, `FareBot`, `crible`, `tradeclaw`, `Deals-Scraper`, `pricetrack`),
Apache-2.0 (`changedetection.io`, `crawl4ai`, `OpenBB`) and BSD-2-Clause (`apprise`) all permit reuse
with attribution and notice preservation. MIT requires the copyright and permission notice to be
included in all copies or substantial portions — including in derived AUREX files.

### 8.2 Excluded by licence

- `LXSCA7/gorimpo` — **PolyForm Non-Commercial**. Its terms forbid commercial use. It may inform
  architecture but must not enter any AUREX product path.
- `passivebot/facebook-marketplace-scraper` — **no detected licence**, and the repository is archived.
  Public visibility is not permission. Reuse is not available.
- `DIYgod/RSSHub` — AGPL-3.0. Usable only as an isolated process, never linked into AUREX.

### 8.3 Dependency-level notes

- `price-parser` (BSD-3-Clause) is **not** suitable as the price normaliser. Verified locally it parsed
  `Rs.1299` as `0.1299`, lost the sign on `-5` (yielding `5`), and read `1299,000` as `1299000`. Keep and
  adapt the explicit `Decimal` parser from `python-price-drop-alerts` instead.
- `selectolax` (MIT), `jsonpath-ng` (Apache-2.0) and `httpx` (BSD-3, `requires_python >= 3.8`) are
  permissive and Python-3.11 compatible if an extraction or HTTP dependency is ever needed.
- Hosted-service wrappers — `crawlbench/facebook-marketplace-alert-bot`, `BelNaruto/classifieds-deal-alert-telegram-bot`
  (RapidAPI) and `apiguru-app/amazon-scraper-v2` (hosted API with keyless, API-key and x402 commercial
  models) — are **not** core dependencies. Their alert UX is worth noting; their runtime listing access
  is not available to AUREX.

### 8.4 AUREX provenance gap

`/home/user/AUREX` has **no root `LICENSE` file** and the GitHub repository reports `license: none`.
Before any upstream code is copied in, the project must:

1. establish its own licence;
2. create a source-provenance record per adopted component (upstream URL, exact commit, licence text,
   NOTICE file, copyright line, and the set of files or functions derived);
3. preserve required upstream attribution in the derived files.

changedetection.io and RSSHub both ship `NOTICE`/`ACKNOWLEDGEMENTS` files that must travel with any
adopted portion.

---

## 9. Gaps this survey exposes in the current AUREX code

1. **Stale-opportunity detection is missing.** `core.parse_leads` checks that an issue is open and
   carries the expected labels, and excludes pull-request-shaped items. It does **not** detect an
   archived or stale repository, and it does **not** detect a competing pull request. A live `psf/requests`
   timeline read during the survey returned `commented`, `closed`, `commented`, `commented`, `locked` —
   the cross-reference signal that `bounty-check` uses and that `core.parse_leads` currently ignores.
   This is the same class of defect a marketplace adapter must not reproduce: a listing that was sold or
   re-priced after observation.
2. **No marketplace capability is registered.** `capabilities.py` registers only
   `research.github_bounties` / `scan`. A new capability needs its own fixed destination policy, limits,
   receipts, source-digest health check and independent deployment verification.
3. **No project licence or provenance record.** See §8.4. This blocks the direct-adaptation path that
   §3.2 otherwise makes attractive.

---

## 10. Testing and evidence requirements for any future adapter

- **Offline fixtures only.** No live marketplace, stock or price endpoint in the repository test suite.
  Fixtures are synthetic and labelled as such, consistent with `docs/browser-fixture.md`.
- **Per-adapter fixtures.** One HTML or JSON fixture per source shape, including a blocked or
  partial-response fixture and an ambiguous-price fixture.
- **Behavioural tests to reproduce.** First-run baselining suppresses alerts for pre-existing listings;
  per-source/per-query dedup prevents re-alert; an unchanged run leaves state byte-identical; a single
  failing source does not abort the sweep; a challenge/401/403 becomes an owner-intervention state; a
  sold or re-priced listing is rejected as stale before evaluation.
- **Deterministic rules.** Evaluation functions are pure and table-tested. Baseline and discount scoring
  follow FareBot's midpoint-typical-price pattern; an ambiguous price raises rather than guessing,
  following changedetection's `filtered_price.py`.
- **Surveys run during this research.** `listing-monitor` 11 passed. `bounty-check` 32 passed.
  `python-price-drop-alerts` 113 non-web tests passed, but installation and web-view collection fail on
  Python 3.11 (declares 3.12; f-string with a backslash). `2scraper/facebook-marketplace-scraper` 31
  passed, 4 skipped. FareBot exposes 448 test functions with live tests behind a `live` marker.
  changedetection.io exposes 189 test files and roughly 1,076 test functions.
- **Receipts.** Every observation produces a receipt binding provider identifier, URL, capture timestamp,
  content digest, capability version and the destination actually used — in the style of
  `targeted_research.py`, and explicitly non-executable.

---

## 11. ADR-0006 and permitted-access constraints

Every candidate was checked against the permitted-access rule: prefer official APIs and permitted
HTTP/RSS interfaces; use browser automation only where explicitly allowed; respect robots and terms;
never bypass CAPTCHA, MFA, paywalls or access controls; bound hosts, egress, retries, payloads and
credentials; and treat challenge responses as owner-intervention states.

Applied consequences:

- **Official APIs first** — Etsy Open API v3 and eBay Browse both satisfy this outright; the scrapers do
  not.
- **Destination restrictions** — the capability, not the agent, fixes the destination allowlist.
  changedetection.io's `validate_url.py` SSRF guard is the reference implementation.
- **Credential handling** — Etsy's `keystring:shared_secret` header, eBay's client-credentials bearer
  and RSSHub's Mercari route each require a different credential shape; each needs its own ADR-0006
  credential record and secure storage, and no credential is read from configuration at runtime.
- **Egress and retries** — a 429 with `retry-after` (Etsy) must be honoured, not worked around by
  changing hosts, proxies or identities.
- **No anti-bot inheritance** — changedetection.io's `PLAYWRIGHT_BYPASS_CSP=true` default, Crawl4AI's
  `robots=False` default, and the 2scraper project's CAPTCHA/paid-browser paths are all excluded.
- **Challenges stop the run** — an expired session (`deal-hunter-bot`'s `AUTH_EXPIRED`) or a login wall
  produces an owner-intervention receipt and no further automated attempt.

---

## 12. Final ranked recommendation

1. **Adapt `manishgupta412/python-price-drop-alerts`'s** `models.py` / `fetch.py` / `extract.py` /
   `parse_price.py` / `rules.py` / `state.py` boundary set as the observation and evaluation core,
   replacing its mailer with an AUREX adapter and its JSON state file with durable AUREX storage.
2. **Reimplement `YarSav1/listing-monitor`'s** source-adapter / pure-filter / dedup / baselining shape
   as the marketplace integration pattern. Do not vendor the project; it is a single-maintainer, zero-star
   repository with no releases.
3. **Select the Etsy Open API v3 `findAllListingsActive` endpoint as the first source**, pending owner
   confirmation of Personal App versus Commercial Access approval and of the intended-use wording.
4. **Hold `changedetection.io` as the standalone-platform alternative**, contingent on resolving its
   Python-floor conflict, auditing its 70 advisories, and disabling the CSP-bypass default.
5. **Keep RSSHub's Mercari route and Crawl4AI conditional** behind isolation, pending AGPL, dependency,
   robots and output-validation review.
6. **Keep the market/stock track to pattern reuse only** — `crible` for local-first reproducible
   screening, `tradeclaw` for auditable signal ledgers — until a concrete market-data source passes the
   same official-API and permitted-access review.
7. **Do not begin with a dashboard.** P4 begins with targeted research and qualified source adapters;
   a marketplace capability is not production-cleared merely because an open-source implementation exists.
   A full dashboard remains gated behind the existing single-draft restart qualification.
