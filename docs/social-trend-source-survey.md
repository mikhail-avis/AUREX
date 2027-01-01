# Social trend scanning: source survey

Date: 2026-01-01
Branch: `arena/db83f7cc-aurex` (base `7df0f8c`)
Status: research only. No implementation, no live target scan, no paid service, no credential use, no access-control bypass, no remote publication.

Scope: find reusable open-source GitHub projects for detecting trends on social platforms — a Reddit
thread that has taken off, an Instagram reel that has gone viral — and, specifically, for
distinguishing an organic trend from an obvious marketing push of an item or an idea. Rank by AUREX
fitness; inspect licences, architecture, dependencies, advisories and tests; identify adaptable
patterns and a viable source selection.

Governing documents read first: ADR-0002 (third-party reuse, dependency review, isolation, evidence),
ADR-0005 (capability development), ADR-0006 (authenticated web), ADR-0016 (evidence-driven execution),
`docs/browser-fixture.md`, `docs/blueprint-continuation.md`.

---

## 1. Verdict

1. **One project dominates: `mvanhorn/last30days-skill`** (MIT, 89,212 stars, 481 test files, **zero
   runtime dependencies**, stdlib-only). It is the only surveyed codebase that contains every
   capability this task needs at once: multi-source fan-out, cross-source reciprocal-rank fusion,
   per-source trust weighting, per-platform engagement normalisation, velocity and burst detection,
   near-duplicate and single-story-dominance suppression, keyless Reddit acquisition that survives
   the API closure, per-path health with persisted block cooldowns, credential scrubbing, and an
   explicit **signal-quality taxonomy that weights promotional content at zero**.
2. **The most valuable single idea in the survey is not code — it is a taxonomy.**
   `skills/last30days/references/recommendations.md` defines a seven-level weighted scale of
   *signal quality*, where **"Promotional / bootcamp / course-caption" scores 0 and is skipped
   entirely**, and "Pattern across independent sources" (multiple unaffiliated voices converging)
   scores only 2 out of 5. That is a direct, explicit answer to "trends that are obvious marketing
   ploys". It is MIT-licensed, so AUREX may reuse it with attribution.
3. **The "marketing ploy" axis has two other real sources.** `social-freak-ltd/creatorcheck` (MIT)
   supplies a rigorous *engagement-authenticity* scoring model (median-not-mean, like-rate floors,
   view-bot suspicion). `last30days`' own `lib/meta_ads.py` (968 lines) reads the **Meta Ad Library**
   — literally "what a brand is paying to say this month, next to what everyone else is saying" —
   which is the highest-signal marketing-ploy feed available, by definition.
4. **Reddit is the hard constraint, and it is getting harder.** Reddit's free Data API tier is for
   approved **non-commercial** apps only, new public API requests closed on **31 October 2026**, and
   Reddit begins **removing access on 12 January 2027**, ending remaining public access in **March
   2027**. AUREX is a commercial venture system, so a brand-monitoring or lead-generation use case
   sits on the commercial side of Reddit's policy and needs a contract. This is why the *keyless,
   public-surface* acquisition path matters more than the API.
5. **There are free, official, unauthenticated trend feeds** that need no credential at all and are
   therefore the correct starting points: Bluesky's public AppView trends endpoint, Mastodon's public
   per-instance trends API, Hacker News's official Firebase API, Google Trends' RSS feed, and the
   Wikipedia most-read list. These are permitted, stable and free.
6. **No project in the survey actually implements affiliate-link, promo-code or sponsored-post
   detection** — the most direct "is this post pushing a product?" signal. Multiple targeted searches
   returned nothing usable. This is a genuine gap AUREX must fill itself.
7. **Three high-velocity candidates have no licence at all** — `thecoldvaultyt/trend-radar`,
   `pubspro/viral-radar-mcp`, `dungnotnull/trend-scout-super-agent`. Their *ideas* are excellent and
   their code cannot be reused; only independent reimplementation is permitted.

---

## 2. Method and evidence discipline

- 30 repositories cloned read-only into `/tmp/survey2`. Nothing was cloned into the AUREX repository.
- Licences, stars, activity and advisory counts came from the GitHub API, not README claims.
  Every "no licence" finding was confirmed against the filesystem as well.
- Security advisories were read from `GET /repos/{repo}/security-advisories`. **All six leading
  candidates report zero advisories.**
- The leading candidate's library was imported and its pure functions executed on Python 3.11 in an
  isolated `/tmp/venv-pda` environment; results are quoted verbatim in §4.
- Two Python-3.12-only syntax constructs were patched **in the /tmp clone only** to let the
  upstream suite run on 3.11. Both patches are recorded in §10 — they are measurements, not patches
  to AUREX.
- No social platform was queried. No Reddit, Instagram, TikTok, Bluesky or Google Trends endpoint was
  called. Where a project's access assumptions could not be confirmed without a live request, that is
  stated as an open item for owner verification rather than asserted.

---

## 3. The constraint that shapes everything: Reddit's API is closing

This is the single most consequential fact for the task, and it arrived from Reddit's own help
documentation plus Reddit's own announcements as reported by secondary sources.

**Confirmed from Reddit's official Data API Wiki (updated 2026-05-11) and Developer Platform page:**

- OAuth is **mandatory**. "Traffic not using OAuth or login credentials will be blocked."
- Free limit is **100 queries per minute per OAuth client id**, averaged over a 10-minute window to
  allow bursts.
- Every response carries `X-Ratelimit-Used`, `X-Ratelimit-Remaining` and `X-Ratelimit-Reset`
  (the last is a count of seconds, not a timestamp).
- A descriptive `User-Agent` in the form `<platform>:<app id>:<version> (by /u/<username>)` is
  required; generic agents such as `Python/urllib` are "drastically limited".
- API calls go to `oauth.reddit.com`, not `www.reddit.com`. Bearer tokens expire after one hour.
- Deleted content must be deleted from local storage; Reddit "recommends deleting stored user data
  within 48 hours".
- "You must request access and get explicit approval before accessing any Reddit data through our
  API." Registering several accounts or sending several requests for the same use case is not allowed.
- Commercial use is defined broadly — "any use of our services by a business or on behalf of a
  business or as part of a monetized product or service" — and requires a contract. Reddit's own
  example list names **"a brand monitoring or lead generation product"**, which is precisely AUREX's
  intended use.

**Reported from Reddit's own announcements (r/redditdev, 2026-09-30 and 2026-11-12):**

- New requests for public API access **closed 31 October 2026**.
- Reddit **begins removing access on 12 January 2027** for apps that have not registered or answered
  outreach.
- Remaining public API access **ends in March 2027**.
- The only authorised research route is the **Reddit for Researchers** programme.

**Consequence for AUREX.** The free Reddit tier is not a reliable foundation for a commercial
venture system, and it is closing. Three viable postures exist, and AUREX needs the owner's decision:

| Posture | What it means | Risk |
|---|---|---|
| **Apply for approved access** | Register an app, state the use case truthfully, accept a commercial contract | Slow; may be refused; must survive the March 2027 cutoff |
| **Reddit for Researchers** | The sanctioned research route | Programme eligibility and scope unknown to AUREX |
| **Keyless public surfaces** | The `last30days` keyless lane: subreddit listing partials, keyless web-search discovery, archive hydration | Fragile; must respect robots and terms; no post-level upvote score |

The third posture is where the surveyed code is most valuable, because it is the only one that
operates without a Reddit credential and therefore without depending on an approval that may not come.

The independent corroboration for the current state of the keyless path is inside `last30days` itself:
`lib/reddit_public.py` states that "Reddit's anonymous `.json` endpoints return HTTP 403 from every
context since about **2026-05-28**", and `lib/reddit_shreddit.py` documents the replacement — the
`/svc/shreddit/comments/r/{sub}/t3_{id}` partial endpoint, which still serves HTTP 200 HTML with no
API key, embedding each comment as a `<shreddit-comment>` element whose start-tag attributes carry
`score`, `author`, `created` and `permalink`. Its documented limitation is honest and useful: the
comments endpoint carries the real comment count but **not** the post's upvote score.

> **Open item for owner verification.** Whether the shreddit partial endpoint and the subreddit
> listing partials still serve today was **not** tested, because that would mean a live request to
> Reddit. It must be verified by the owner during P4.2 qualification, under ADR-0006, with a receipt.

---

## 4. Ranked candidates

### 4.1 Trend detection engines

| # | Repository | Licence | ★ | Last push | Verdict |
|---|---|---|---|---|---|
| 1 | `mvanhorn/last30days-skill` | MIT | 89,212 | 2026-12-31 | **Adopt from.** Dominant candidate; stdlib-only; verified executable |
| 2 | `mamboyepez17/trendscope` | MIT | 7 | 2026-09-29 | **Adopt from.** Python 3.11; best media-vs-public separation |
| 3 | `flack0x/trendspyg` | MIT | 79 | 2026-12-24 | **Adopt from.** Maintained, licensed Google Trends client |
| 4 | `kastrah/trending-scraper` | MIT | 5 | 2026-06-14 | **Adopt from.** Best per-platform percentile normalisation; proxy path excluded |
| 5 | `social-freak-ltd/creatorcheck` | MIT | 0 | 2026-12-22 | **Adopt from.** The engagement-authenticity model |
| 6 | `meka-im/google-trends-for-agent` | MIT | 1,107 | 2026-12-31 | **Reference.** TypeScript; own runtime |
| 7 | `akvise/trends-checker` | MIT | 412 | 2026-04-08 | **Reference.** Backoff/jitter discipline; default backend is paid |
| 8 | `thecoldvaultyt/trend-radar` | **NONE** | 0 | 2026-11-21 | **Reimplement only.** Best velocity maths; no licence |
| 9 | `pubspro/viral-radar-mcp` | **NONE** | 0 | 2026-05-30 | **Reimplement only.** Clean virality formula; no licence |
| 10 | `dungnotnull/trend-scout-super-agent` | **NONE** | 0 | — | **Reimplement only.** Authenticity model is a stub |
| 11 | `RUIIIOVO/lingxi_sentiment` | Apache-2.0 + non-commercial README clause | 6 | 2026-11-17 | **Reject.** Conflicting terms |
| 12 | `leedlime/omnihawk` | AGPL-3.0 | 1 | 2026-07-23 | **Conditional.** Empty repository |
| 13 | `coolhackboy/open-social-media-scraper` | MIT | 0 | 2026-11-20 | **Reference only.** Requires a paid SocQ key |
| 14 | `salentigno/Fashion_Server_MCP` | **NONE** | 0 | 2026-05-12 | **Reject.** No licence, no README |
| 15 | `GeneralMills/pytrends` | **NONE** | 3,726 | 2024-08-10 | **Reject.** No licence and archived |

---

### 4.2 `mvanhorn/last30days-skill` — the dominant candidate (MIT)

**Why it wins.** It is the only codebase in the survey that is simultaneously: permissive, large,
actively maintained (pushed 2026-12-31, 7,962 forks), security-hardened (OpenSSF Scorecard,
`osv-scanner`, `zizmor`, `dependabot`, `security.yml` workflows), and **dependency-free**.

**Verified executably on Python 3.11.** `pyproject.toml` declares `requires-python = ">=3.12"` and
`dependencies = []`. I imported the library modules directly and exercised their pure functions:

```
imports OK: signals fusion topic_shape cluster_diversity relevance dedupe
            auth_safety permission_preflight bounded_get meta_ads
source_quality('reddit') = 0.6
source_quality('meta_ads') = 0.72
source_quality('unknown') = 0.6
normalized_comment_vote('reddit', 500)     = 0.8180
normalized_comment_vote('hackernews', 500) = 1.0000
normalized_comment_vote('youtube', 500)    = 0.6036
normalized_comment_vote('x', 500)          = 0.6757
is_junk_shape('How do I learn Python?')        = True
is_junk_shape('I feel so tired today')         = True
is_junk_shape('Show HN: a fast JSON parser')   = False
is_junk_shape('Claude Opus 4.8 released to the API') = False
scrub: failed with x-api-key: <redacted> and Bearer <redacted>
MAX_RESPONSE_BYTES: 16777216   MAX_ERROR_BODY_BYTES: 65536
```

The `normalized_comment_vote` result is the important one: **the same raw count of 500 becomes 1.00
on Hacker News, 0.82 on Reddit, 0.68 on X and 0.60 on YouTube.** Any cross-platform trend ranking
that compares raw counts is wrong; this normalises engagement against per-platform reference
log-vote constants (`_VOTE_LOG_REFERENCE` in `lib/signals.py`).

**The pieces AUREX should take, and why:**

| Module | Lines | What it gives AUREX |
|---|---|---|
| `lib/signals.py` | 632 | `SOURCE_QUALITY` per-source trust table (reddit 0.6, x 0.68, meta_ads 0.72, hackernews 0.8, arxiv 0.9, unknown defaults to 0.6); `local_relevance`; `freshness`; `normalized_comment_vote` |
| `lib/fusion.py` | 1,122 | Weighted reciprocal rank fusion over per-(subquery, source) streams, `RRF_K = 60` — a principled, deterministic, pure cross-source combiner |
| `lib/bounded_get.py` | 469 | Owned GET transport with operation deadlines covering DNS *and* body reads; 16 MiB response cap, 64 KiB error-body cap |
| `lib/reddit_health.py` | — | Per-path health with persisted `blocked` cooldown, run-scoped `throttled`, atomic state file, cookie fingerprint that stores only 16 hex characters of a cookie hash — never the cookie |
| `lib/auth_safety.py` | — | Header-token validation that rejects control/non-ASCII characters without echoing the value; secret scrubbing for `Bearer`, `Basic`, `Token`, `x-api-key`, `x-treg-token` |
| `lib/permission_preflight.py` | — | Enumerated endpoint-override keys and provider-credential requirements, checked before any credential is touched |
| `lib/topic_shape.py` | 322 | Deterministic topic naming and junk-shape classification: help-me questions, beginner asks and first-person musings are flagged junk; launch titles and entity-bearing news are not. Pure stdlib, trivially testable |
| `lib/cluster_diversity.py` | 303 | MMR-style near-duplicate penalty with `STORY_CAP = 3` so one event cannot take more than three head slots; each non-primary subquery clearing the relevance floor gets at least one slot |
| `lib/dedupe.py` | — | Hybrid near-duplicate detection: 3-gram Jaccard + token Jaccard, `dedupe_items(threshold=0.7)`, URL-normalising dedup keys |
| `lib/meta_ads.py` | 968 | **Meta Ad Library** — "what a brand is *paying* to say this month, next to what everyone else is saying about it in the other sources" |
| `lib/rerank.py` | — | `judge_blended_score(velocity, worthiness)`; deterministic floors (`RESCUE_FLOOR_MAX`, `INTERACTION_FLOOR`, `FIRST_PARTY_FLOOR`); and `_defang_untrusted_fence`, which stops scraped content from terminating the prompt fence that contains it |
| `lib/reddit_keyless.py` | 1,148 | The keyless Reddit lane: shreddit listing partials with real scores, keyless site-search fragment, a keyless web-search floor, all layered with per-path health |
| `references/recommendations.md` | — | The signal-quality taxonomy (§5.1) |

**`lib/meta_ads.py` deserves its own note.** It is a two-stage discovery-and-enrichment adapter over
the Meta Ad Library, structured as "one keyword ad search resolves which advertiser page the topic
belongs to, then the resolved page's ads inside the run window are pulled cursor-paginated under a
depth cap, deduped to distinct creatives". Its docstring names the exact signal this survey is for:
*"a creative that launched inside the window and already ended — a one-week promo push, exactly the
signal this source exists for."* Its metering is honest about the failure mode: "Every cap here
counts requests issued, never results obtained: an upstream that returns nothing still bills for
being asked." Two upstream quirks are documented from live verification — the keyword endpoint
returns rows under `searchResults` while the company endpoint returns the same shape under
`results`, and `status` defaults to ACTIVE upstream, which would hide a one-week promo push.

**What AUREX must not take.** The project's browser-cookie and CDP lanes (`chrome_cookies.py`,
`cookie_extract.py`, `chrome_cdp.py`, `safari_cookies.py`, `agentcookie.py`) read an owner's logged-in
session. Under ADR-0006 that requires explicit owner enrolment and an isolated session, and it is not
needed for the keyless path. The project itself is disciplined here — `SKILL.md` states "If a site
shows a login wall, bot check, or captcha, call `browse handoff` and let the user sign in. Never
solve a captcha yourself" — and that posture should be copied verbatim.

**Python version.** The project requires 3.12 and enforces it at import: `ensure_supported_python()`
raises `SystemExit(1)` on 3.11. Two library files use Python-3.12-only syntax (PEP 701 nested
f-strings in `lib/hackernews.py:172`, and a backslash inside an f-string expression in
`lib/render.py:6729`); 156 of 158 library files parse cleanly under 3.10 grammar. AUREX has only
Python 3.11 in this environment. **Implication: AUREX re-implements the adapted modules against its
own 3.11 baseline rather than vendoring the package.** That is a normal ADR-0002 third-party reuse
step with provenance records, and it is also what makes the adapted code reviewable line by line.

---

### 4.3 `mamboyepez17/trendscope` — best media-vs-public separation (MIT)

Python 3.11/3.12 — **already AUREX-compatible** — MIT, 67 test files, badge claims 410+ tests,
REST + WebSocket + MCP, and a core path that needs no paid AI API.

Its decisive contribution is structural rather than algorithmic. `analyzer/mood_index.py::_type_weight`
assigns news sources a weight of **0.0**, comments **1.0**, and other social posts **0.7**, so a
press headline can never contribute to a public-mood figure. `analyzer/scorer.py` then scores each
source with saturating components and enforces one discipline AUREX should adopt verbatim:
*"RSS no trae ratio: None → 0.5 (neutro), nunca un valor inventado"* — **an unknown value stays
neutral and is never invented.**

Caveats: the dependency list is heavy (`scrapling`, `anthropic`, `fastapi`, `mcp`, `apscheduler`,
`pysentimiento`, `ollama`, `praw`, `pytrends`) and `pytrends` itself has no detectable licence, so
this is a pattern donor, not a dependency. `praw>=7.8.1` is BSD-2-Clause and well maintained, but
inherits the Reddit access problem in §3.

---

### 4.4 `flack0x/trendspyg` — the licensed Google Trends client (MIT)

`GeneralMills/pytrends` is the classic but has **no detectable licence** and is archived, so it is
unusable. `trendspyg` is the maintained, MIT-licensed replacement: version 2.0.0, Python 3.8–3.14,
31 test files, a pytrends-compatible `TrendReq` surface, a CLI and an MCP server.

It reads `https://trends.google.com/trending/rss` — the public RSS feed, no key — alongside the
undocumented `/trends/api/explore` and `/trends/api/widgetdata/` endpoints. Dependencies are
`requests` and `selenium`; the Selenium dependency is a footprint AUREX should avoid, since
`docs/browser-fixture.md` records that no browser runtime is approved in the AUREX environment.

**Terms boundary:** the `/trending/rss` feed is a published surface; the `/trends/api/*` endpoints
are internal and undocumented. AUREX should prefer the RSS feed and treat the internal endpoints as
requiring separate terms review.

---

### 4.5 `kastrah/trending-scraper` — best per-platform percentile normalisation (MIT)

Its `trending_scraper/items.py` and `storage.py` do the right thing: every item is scored by
**percentile within its own platform**, recomputed after each write
(`storage._update_percentiles()`), because "swamp text platforms" with raw counts. That is the same
correction `last30days` makes with `_VOTE_LOG_REFERENCE`, arrived at independently — good evidence
that it is the correct approach rather than one project's idiosyncrasy.

Its architecture is also clean: one `Item` schema per platform, SQLite upsert on `(platform, id)`,
and a `max-engagement` upsert so re-observations keep the peak value for a trend history.

**Excluded:** the optional `--brightdata` path uses the **Bright Data Web Unlocker** proxy to get
past bot-walled pages. That is an anti-bot circumvention service and stays outside AUREX under
ADR-0006. The project also depends on Playwright for TikTok. The Jina reader is the acceptable
alternative fetch path.

---

### 4.6 `social-freak-ltd/creatorcheck` — the engagement-authenticity model (MIT)

This is the sharpest answer to "is this viral or is it bought?" anywhere in the survey. Its
`docs/scoring.md` is a rigorous, deterministic model that AUREX can reimplement directly:

| Rule | Threshold | Meaning |
|---|---|---|
| **Median, not mean** | `meanViews / medianViews > 2.5` → `OUTLIER_INFLATED_MEAN` | One viral upload makes a channel look many times bigger than a normal upload will perform |
| **Settled posts only** | ≥ 7 days old; < 3 posts with view counts → `insufficient_data` | A two-day-old video has not finished accumulating views |
| **Like-rate floor** | YouTube 2.0%, TikTok 2.0%, Instagram 1.5% | Real audiences leave likes at a steady rate; bought views do not |
| **View-bot suspicion** | median like rate < 0.8% on videos with ≥ 5,000 views → `VIEW_BOT_SUSPECTED` | Bought views come with almost no likes or comments |
| **Shorts dilution** | ≥ 50% of sampled videos are Shorts → `SHORTS_DILUTION` | A Shorts audience is not the audience a long-form buy reaches |
| **Fair price** | `fairPrice = (medianViews/1000) × targetCpm` | What a sponsored placement is actually worth |

Its flag wording is deliberately careful, and that care should be copied: *"It means the engagement
doesn't match the views. It doesn't prove who bought them or why."* AUREX's evidence model requires
exactly that separation between observation and inference.

It also degrades honestly: "When TikTok or Instagram blocks you, creatorcheck keeps what it already
has, prints one short message, and gives you two choices." TypeScript/Node ≥ 20, three runtime
dependencies (`@modelcontextprotocol/sdk`, `citty`, `zod`). A pattern donor, not a dependency.

---

### 4.7 `meka-im/google-trends-for-agent` and `akvise/trends-checker` — reference only

`google-trends-for-agent` (MIT, 1,107 stars, TypeScript) describes itself as "calibrated daily
search volume via 59 Google [endpoints]" and ships a CLI and MCP server. It is the largest
maintained Google Trends alternative but introduces a Node runtime and its own `dsh` framework —
disproportionate for AUREX.

`trends-checker` (MIT, 412 stars, Python 3.11+) is the better-behaved reference for the one thing
AUREX actually needs: **exponential backoff with jitter** —
`delay = backoff_factor * (2 ** attempt) + random.uniform(0, jitter)` — plus explicit `--sleep`,
`--backoff` and `--jitter` flags, and a DataForSEO backend. The DataForSEO backend is a paid
service and must not become a dependency; the backoff discipline is the transferable part. Note it
also ships a `cookie.txt`, which is the authentication pattern AUREX must not adopt casually.

---

### 4.8 `thecoldvaultyt/trend-radar` — the best velocity maths, but no licence

This repository contains the single most directly relevant scoring routine in the survey, and it
**cannot be reused** — no `LICENSE` file, and the GitHub API confirms no licence.

`trend_agent/scoring.py` is described as "Clustering + the 'viral velocity' maths. No ML
dependencies — pure Python", and its pipeline is: keywords → greedy Jaccard clustering → velocity →
`is_spike` hard gate → dedup against already-alerted stories. The maths is:

```python
lam = len(base) / max((b - w) / 3600, 1)      # baseline articles/hour
n   = len(win) * (60 / WINDOW_MIN)             # window articles/hour
z   = (n - lam) / math.sqrt(lam + 1)           # Poisson-style z-score
accel = n / (lam + 0.5)
```

and the composite saturates each component so no single source dominates — z-score → 35 points,
distinct outlets → 30, Reddit upvotes/hour → 15, Google Trends traffic → 20 — with a lane bonus.
`is_spike` then hard-gates on *both* breadth and acceleration: *"A story must be spreading across
outlets AND accelerating."* Re-alerting uses an escalation factor of 1.8× on the previous velocity.

Its `config.py` also encodes a deep-water lane whose stories get a velocity bonus and a lower outlet
bar, with a curated false-positive list (`"seat", "seats", "season", "search", "seattle", "seal"`,
…) so lane matching does not fire on incidental substrings.

**AUREX must reimplement this from scratch.** The concepts are unprotectable; the code is not
available. Reimplementation is clean because the maths is fully specified by the description above.

Its `requirements.txt` is `feedparser`, `requests`, `anthropic`, `python-dotenv` — and the LLM judge
is called **only for clusters that already passed the velocity gate**, which is exactly the
deterministic-gate-then-advisory shape AUREX's `assessment.py` already uses.

---

### 4.9 `pubspro/viral-radar-mcp` — clean virality formula, no licence

`computeViralityScore(score, comments, createdAt)` blends three normalised factors:

```
velocity        = (score + 2 × comments) / ageHours
velocityNorm    = tanh(log10(velocity + 1) / 2.5)
engagementNorm  = tanh(log10(score + 2×comments + 1) / 4)
recencyNorm     = 1 / (1 + ageHours / 24)          # half-life ≈ 1 day
viralityScore   = round(1000 × (0.5·velocity + 0.3·engagement + 0.2·recency)) / 10
```

Comments are weighted 2× because they are the harder-to-fake engagement, the log+tanh squash stops
one mega-viral post flattening everything else, and the result is comparable across Reddit upvotes,
HN points and X likes. This is compact, deterministic and directly reimplementable.

**Two cautions.** No licence, so reimplementation only. And its Reddit path uses
`reddit.com/search.json` and `/r/{sub}/hot.json` — surfaces that `last30days` records as returning
403 from every context since 2026-05-28. This project may be non-functional on Reddit today; that
must be verified by the owner, not asserted.

### 4.10 `dungnotnull/trend-scout-super-agent` — promising claims, stubbed implementation

The README leads with exactly the right claim: *"Separate genuine tech breakthroughs from hype,
astroturfing, and noise… filters out fake stars, manipulated signals, and astroturfed launches."*
The `src/scoring/` directory is a rich decomposition — `authenticity_filter.py`, `velocity_scorer.py`,
`momentum_scorer.py`, `fork_ratio_scorer.py`, `contributor_scorer.py`, `release_cadence_scorer.py`,
`kol_scorer.py`, `kol_registry.py`, `kol_weight_learner.py`, `readme_quality_scorer.py` — combined
through `composite_scorer.py`, with `basic_scorer.py` applying an `authenticity_multiplier` and
quarantining anything below 0.7.

**But the implementation is a stub.** `src/nlp/clone_detector.py` is three lines whose
`detect_clone_spam` returns `0.0`. `scripts/train-authenticity-model.py` writes a metadata file
claiming `accuracy: 0.92` with `training_samples: 0` and hardcoded feature importances. No licence
either.

**Useful nonetheless:** the *scorer decomposition* is a good pattern for AUREX — many small,
single-purpose deterministic scorers, one composite, and a quarantine band — and the documented
astroturf heuristic is concrete: *"Sudden 1-day 50% star spike followed by flat growth = likely
astroturfed."* The classification model itself must be built from scratch.

---

### 4.11 `RUIIIOVO/lingxi_sentiment` — conflicting terms

Apache-2.0 in the licence file, but the README states **"本项目仅供学习参考，未经授权严禁商用"**
(*for learning and reference only; commercial use strictly prohibited without authorisation*).
An added restriction contradicts the licence. Treat as restricted and do not reuse. The underlying
idea — a public-opinion platform with hot-search aggregation, word clouds, sentiment trend analysis
and alerting, on a Django backend — is worth noting but not worth the terms conflict.

---

### 4.12 Excluded for commercial or licence reasons

- `leedlime/omnihawk` — AGPL-3.0, and the repository contains only a LICENSE file with no README,
  no code and no releases. Nothing to reuse.
- `coolhackboy/open-social-media-scraper` — MIT, but it is a static web app that calls the
  **SocQ hosted API with the user's own key**; every run is billed to that account. It is a UI
  reference, not a dependency.
- `SocQAPI/tiktok-creative-center-api` — MIT, but it is API *examples* for the hosted
  `api.socq.ai` service (Top Ads, Ad Analysis, Trending Hashtags). Useful as a **specification** of
  which TikTok Creative Center surfaces matter; unusable as a dependency.
- `salentigno/Fashion_Server_MCP` — no licence, no README.
- `GeneralMills/pytrends` — no licence, archived since 2024. This matters: the most widely used
  Google Trends client cannot be reused, which is precisely why `trendspyg` matters.

---

## 5. The "obvious marketing ploy" axis

The user asked specifically for trends that are obviously marketing pushes. Four mechanisms emerged,
in descending order of signal quality.

### 5.1 Signal-quality taxonomy — the direct answer (MIT, `last30days`)

`skills/last30days/references/recommendations.md` defines a weighted scale:

| Weight | Signal |
|---|---|
| 5 | **Practitioner testimony** — first-person use with specific reasoning, versions or workflow detail |
| 4 | **Expert defection / authority move** — an insider publicly switching, endorsing or picking |
| 4 | **Measurable claim** — a specific number, benchmark or production adoption proof |
| 3 | **Reasoned comparison** — side-by-side analysis with tradeoffs named |
| 2 | **Pattern across independent sources** — multiple unaffiliated voices converging on the same pick |
| 1 | **Descriptive mention** — "X is a Python framework"; existence, not recommendation |
| **0** | **Promotional / bootcamp / course-caption** — "comment CODE for my course" — **skip entirely, do not count** |

It also separates *"what EXISTS"* from *"what is RECOMMENDED"*, puts the non-recommended mentions in
an "Also mentioned" section with a one-line reason, and states the core failure mode plainly:
*"counting when you should have judged… Mention count rewards whatever is already popular, which is
rarely what is actually recommended."*

And it insists on the **delta**, not the level: *"Lead with the 30-day DELTA, not the status-quo
baseline. 'Python has 15 mentions' is not a delta; 'Flask creator switched to Go this month' is."*
That is exactly the definition of a trend as opposed to a popularity — a rising change rather than a
high value — and it is the distinction AUREX's opportunity model needs.

**This is the single most transferable artefact in the survey.** It is MIT, it is prose rather than
code, and AUREX can encode it as a deterministic signal classifier with a documented weight per
class.

### 5.2 Paid-ad libraries — the highest-signal marketing feed (MIT, `last30days`)

`lib/meta_ads.py` reads the **Meta Ad Library**. A brand running a campaign is, by definition,
pushing an item, and the ad library publishes exactly that. The module's framing is the right one:
it reports what a brand is *paying* to say, next to what everyone else is saying about it in the
other sources. TikTok Creative Center's **Top Ads** surface is the same idea for TikTok and is
documented by several surveyed repositories.

This is the most direct route to "an obvious marketing ploy" — and it is more reliable than trying
to infer promotion from a post's text.

### 5.3 Engagement authenticity — is the virality bought? (MIT, `creatorcheck`)

The rules table in §4.6. The key insight is that **bought views carry no likes**: a median like rate
under 0.8% on posts with ≥ 5,000 views is a strong signal of purchased reach. Combined with the
median-not-mean rule, this distinguishes "one thing genuinely took off" from "a channel looks big".

### 5.4 Source independence and dominance suppression

Three independent projects converge on the same idea:

- `last30days`: `cluster_diversity.py` caps one story at 3 head slots and penalises near-duplicates
  MMR-style; `references/recommendations.md` weights "multiple unaffiliated voices converging" at 2
  — deliberately *low*, because convergence is weaker evidence than a single practitioner testimony.
- `trend-radar`: `is_spike` requires spread across **distinct outlets** *and* acceleration; a story
  confined to one outlet does not qualify.
- `trendscope`: news sources contribute 0.0 to the mood index, so the press can never be mistaken
  for the public.

### 5.5 The gap: no project detects affiliate or sponsored posts

Targeted searches for affiliate-link detection, UTM/attribution extraction, promo-code detection,
referral-spam filtering, shill detection, promotional-post classification and sponsored-content
identification returned **no usable project**. The nearest results were Laravel/WordPress UTM
capture packages (the wrong direction — they *add* parameters) and an email spam categoriser.

This matters because "pushing an item" in practice often means a link with `?tag=`, `utm_source=`,
`ref=`, `ascsubtag=`, `irgwc=`, or an affiliate-parameterised storefront URL — detectable with a
deterministic URL-pattern rule, but no surveyed project implements it. AUREX would have to write
that rule itself, and it is a good candidate for a first Nexus engineering task because it is
purely deterministic, testable offline, and needs no platform access.

---

## 6. Free, official, unauthenticated trend sources

These need no credential, no approval and no paid tier, and they are the correct starting points
under "official APIs first". Confirmed from platform documentation and from the surveyed
implementations.

| Source | Endpoint | Auth | What it gives |
|---|---|---|---|
| **Bluesky trends** | `GET https://public.api.bsky.app/xrpc/app.bsky.unspecced.getTrends` | none | Named topics with description, post count, status (`trending` / `cooling` / `stale`), category, example accounts |
| **Bluesky fallback** | `.../app.bsky.unspecced.getTrendingTopics` | none | Topic list only — no counts, status or accounts |
| **Mastodon trends** | `GET /api/v1/trends/tags` and `/api/v1/trends/links` on each instance | none | Today's uses, participating accounts, 7-day totals — per instance, not global |
| **Hacker News** | Official Firebase API | none | Points, comment counts, `created_at` — the cleanest engagement data of any source |
| **Google Trends** | `https://trends.google.com/trending/rss` | none | Daily trending searches with approximate traffic volume |
| **Wikipedia** | Most-read list | none | Daily pageview counts — a slow, honest interest signal |

Three cautions to carry forward. Bluesky's endpoints sit in the `unspecced` namespace: Bluesky marks
them provisional and their fields can change without notice, so a collector must be schema-tolerant
and degrade gracefully. Mastodon trends are **per instance**, so "trending on Mastodon" means
"trending on the instances you happened to query". And Bluesky publishes **no follower history and
no growth endpoint** — a rising-topic signal therefore has to be built from repeated snapshots
rather than read from the API.

The Apify actor `mortenm/social-trends-radar` documents this exact official-feed set and its
cross-platform matching design (normalise case, accents, punctuation and `#hashtags`, then match
conservatively — *"a wrong match is worse than a missed one"*). It is a paid hosted service and is
therefore **not** a dependency; it is a useful specification of the official surface.

---

## 7. Reusable patterns worth adopting

### 7.1 Source trust and per-platform normalisation

`SOURCE_QUALITY` plus `normalized_comment_vote`. Never compare raw engagement counts across
platforms. AUREX's `assessment.py` already ranks evidence; this gives it a principled per-source
weight and a way to make cross-platform engagement comparable. Unknown sources default to 0.6
rather than to a fabricated score.

### 7.2 Cross-source fusion

Weighted reciprocal rank fusion (`fusion.py`, `RRF_K = 60`) over per-(subquery, source) streams is
deterministic, order-independent and needs no training data. It is a better fit for AUREX's
evidence-driven model than any learned ranker, because it is inspectable: a reviewer can see exactly
which source contributed which rank.

### 7.3 Velocity as z-score against a baseline, not an absolute

`trend-radar`'s Poisson-style z-score — `(window_rate - baseline_rate) / sqrt(baseline_rate + 1)` —
plus an acceleration ratio, with a hard gate requiring **both** breadth (distinct outlets) and
acceleration. This is the right shape for "a Reddit thread that has taken off": a thread's comment
rate against its own recent baseline, not against a fixed threshold.

### 7.4 Baseline-relative engagement, not peak engagement

`creatorcheck`'s median-not-mean rule and `trending-scraper`'s per-platform percentile both encode
the same truth: **the peak is not the trend**. AUREX should store per-item history and compare
against the item's own median, not against a global leaderboard.

### 7.5 Per-path health with persisted cooldowns

`reddit_health.py`: `blocked` (403, challenge page, logged-out marker) persists for a TTL across
runs and later runs skip the path without asking; `ok` persists and clears any skip; `throttled`
(429 after one retry) skips for the rest of that run only and is never persisted; `error` and
`empty` skip nothing. The state file is written by atomic replace, and the cookie fingerprint
stores only 16 hex characters of a hash — never the cookie. This maps directly onto AUREX's
ADR-0006 requirement that a challenge becomes an owner-intervention state rather than something to
work around.

### 7.6 Untrusted content cannot break out of its fence

`rerank.py::_defang_untrusted_fence` rewrites the literal closing tag inside scraped content so a
post cannot terminate the prompt fence that contains it — while deliberately *not* altering the
evidence otherwise, because "altering evidence to defend the fence would corrupt what the judge
scores". AUREX feeds untrusted social text into a local model; this fence, and that reasoning
about not corrupting evidence, should be adopted as-is.

### 7.7 Deterministic gate before advisory judgement

`trend-radar` calls the LLM judge only for clusters that already passed the velocity gate;
`last30days` applies `FIRST_PARTY_FLOOR`, `INTERACTION_FLOOR` and `RESCUE_FLOOR_MAX` before the
judge sees anything, and blends velocity with worthiness. This is the same shape as AUREX's
`assessment.py` and `venture_feasibility.py`: deterministic evaluation first, advisory judgement
second, `executable=False` throughout.

### 7.8 Unknown stays unknown

`trendscope`'s rule that a missing ratio is 0.5 (neutral) and never an invented value. AUREX's
`targeted_research.py` already validates provider ID, issue number, URL, labels and lead hash and
emits non-executable evidence; this is the same discipline applied to trend metrics.

---

## 8. AUREX integration boundaries

### 8.1 Pipeline shape

```
  discovery  ->   observation   ->   deterministic evaluation  ->  freshness validation  ->  advisory assessment
 (intent)        (typed, redacted)     (pure, weighted)                (re-check)              (executable=False)
```

- **Observation** is the only stage that touches a network. It emits typed, redacted records with a
  provider identifier, canonical URL, capture timestamp and content digest.
- **Evaluation** is pure. It combines source trust, per-platform normalised engagement, velocity
  against baseline, cross-source corroboration and the signal-quality taxonomy.
- **Freshness validation** rejects anything that stopped trending, was sold, was edited, or whose
  source has gone stale.
- **Advisory assessment** keeps AUREX's existing semantics: explicit assumptions, `executable=False`,
  and no claim of actual profit.

### 8.2 Capability registry

`src/aurex/capabilities.py` currently registers only `research.github_bounties` / `scan` version
`1.0.3`, bound to a fixed endpoint, query and limits, with source-digest health checks and
independently signed deployment verification. A trend adapter requires a **new immutable capability**
— e.g. `research.social_trends` / `observe` — with its own fixed destination allowlist, fixed
per-source query budget, persisted per-path health, receipts, and independent qualification. It must
not be registered for execution until P4.2 evidence exists.

### 8.3 Destination and access policy

- **Fixed destinations in the capability**, not in agent-supplied configuration. Every surveyed
  project that reads an endpoint override from the environment (`permission_preflight.py`'s
  `ENDPOINT_OVERRIDE_KEYS`, `trend-radar`'s `LAST30DAYS_API_BASE`) is a pattern AUREX must **not**
  copy, because AUREX's threat model requires the destination to be fixed by the capability.
- **No proxy or unlocker services.** Bright Data Web Unlocker, ScrapeCreators, Bright Data proxies,
  2Captcha and paid browser farms are excluded.
- **Challenge and expiry are owner-intervention states.** A 403, a captcha, a login wall or an
  expired session produces a receipt and a persisted path cooldown — never a retry with a different
  tactic, a different identity or a different egress.
- **Redaction.** The recipe is `auth_safety.py`: strip and validate header tokens, reject control and
  non-ASCII characters without echoing the value, and scrub `Bearer` / `Basic` / `Token` /
  `x-api-key` from any text that leaves the adapter.
- **Rate limits are read, not guessed.** Reddit publishes `X-Ratelimit-Remaining` and
  `X-Ratelimit-Reset`; Etsy publishes `x-limit-per-second`, `x-limit-per-day` and `x-remaining-today`.
  AUREX must read those headers, sleep until reset, and treat 429 as "slow down", never as "retry
  elsewhere".

### 8.4 What AUREX must not do

- Must not scrape Instagram, TikTok or Facebook. No surveyed project provides a permitted route, and
  the Instagram/TikTok projects surveyed (`omkarcloud/tiktok-scraper`, `lectorkoba-git/tiktok-video-hashtag-scraper`,
  `cl0ax/TikTok-Trending-Scraper`) are either unlicensed, hosted-service wrappers or Selenium
  scrapers. `creatorcheck` documents the reality plainly: Instagram serves a login page after three
  to ten profile lookups, and TikTok shows a bot check after a few — from a home connection, let
  alone a datacentre IP.
- Must not read an owner's logged-in session without explicit enrolment and an isolated session.
- Must not use a paid hosted data API as a dependency.
- Must not build a "trending dashboard" before the adapter exists. P4 begins with targeted research
  and qualified source adapters; a dashboard remains gated behind the existing single-draft restart
  qualification.

---

## 9. Licensing, terms and provenance

### 9.1 Reusable

MIT: `last30days-skill`, `trendscope`, `trendspyg`, `trending-scraper`, `creatorcheck`,
`google-trends-for-agent`, `trends-checker`, `producthunt-sdk`, `Bsky-Trends-API`. BSD-2-Clause:
`praw`, `asyncpraw`. MIT requires the copyright and permission notice to travel with any derived
file.

### 9.2 Not reusable

- **No licence at all** — `trend-radar`, `viral-radar-mcp`, `trend-scout-super-agent`,
  `Fashion_Server_MCP`, `GeneralMills/pytrends`, `passivebot/facebook-marketplace-scraper`.
  Independent reimplementation only.
- **AGPL-3.0** — `RSSHub` (from the companion marketplace survey), `omnihawk`. Isolated process only.
- **PolyForm Non-Commercial** — `LXSCA7/gorimpo` (companion survey). Excluded from any product path.
- **Conflicting terms** — `lingxi_sentiment` (Apache-2.0 file plus a README non-commercial clause).
- **Hosted-service dependencies** — `SocQAPI/tiktok-creative-center-api`,
  `coolhackboy/open-social-media-scraper`, `akvise/trends-checker`'s DataForSEO backend,
  `Beyonce`/Apify actors.

### 9.3 Platform terms

- **Reddit**: scraping without prior written consent is prohibited by the User Agreement; the
  Responsible Builder Policy extends to "commercial and non-commercial mining, scraping"; the only
  authorised research route is Reddit for Researchers; commercial use requires a contract; deleted
  content must be deleted locally.
- **Google Trends**: the RSS feed is a published surface; the `/trends/api/*` endpoints are internal
  and undocumented and need separate review.
- **Bluesky**: the trend endpoints are `unspecced` and may change without notice — schema-tolerant
  collectors only.
- **Meta Ad Library / TikTok Creative Center**: public ad surfaces, but each platform's ad-library
  terms apply to how the data may be stored, displayed and reused.

### 9.4 AUREX provenance gap (carried forward)

`/home/user/AUREX` still has **no root `LICENSE` file**, and the GitHub repository reports
`license: none`. Before any upstream code is copied in, the project must establish its own licence,
create a per-component source-provenance record (upstream URL, exact commit, licence text, NOTICE,
copyright line, derived files or functions), and preserve required upstream attribution. For
`last30days` this specifically means preserving the MIT notice for any adapted module and recording
that `last30days-skill` v5.1.2, commit `<pinned>`, was the source.

---

## 10. Testing and evidence requirements

- **Offline fixtures only.** No live social platform in the repository test suite. Fixtures are
  synthetic and labelled as such, consistent with `docs/browser-fixture.md`.
- **Per-source fixtures.** One fixture per source shape, plus blocked, throttled, empty and
  schema-changed responses.
- **Behavioural tests to reproduce.** A Reddit 403 persists the path skip and later runs do not ask
  it; a 429 skips for the run only and is not persisted; an unknown ratio stays neutral rather than
  being invented; the same raw count of 500 normalises differently per platform; one story cannot
  take more than three head slots; promotional content scores zero and is excluded from ranking;
  scraped text containing the closing fence tag cannot terminate the fence; a source that changes
  shape degrades rather than crashing.
- **Deterministic evaluation.** All scoring functions are pure and table-tested. The velocity
  z-score, acceleration ratio, per-platform normalisation, percentile normalisation, like-rate floors
  and signal-quality weights each get explicit test tables with known inputs and expected outputs.
- **Suites measured during this survey.**
  - `last30days-skill`: a curated selection of **12 test files (signals, fusion, cluster diversity,
    relevance, Reddit relevance ranking, meta ads, meta ads normalise, topic shape, rerank,
    PR32 signals/relevance/rerank/cluster/fusion/dedupe, dedupe v3, secret hygiene) all passed** on
    Python 3.11 in the isolated environment, after patching two Python-3.12-only syntax constructs in
    the /tmp clone: `lib/hackernews.py:172` (PEP 701 nested multi-line f-string) and
    `lib/render.py:6729` (backslash inside an f-string expression). 156 of 158 library files parse
    cleanly under 3.10 grammar.
  - `last30days-skill` full suite: launched over all 481 test files and measured to **61% before the
    harness aborted while formatting a failed test's longrepr** — `NotImplementedError: cannot
    instantiate 'WindowsPath' on your system`, raised from pytest's own `tmp_path_factory` teardown.
    That is a Linux-sandbox artefact in the project's Windows-specific test, not a defect in the
    modules under review. Progress counters to that point: **4,818 passed, 28 failed, 14 skipped,
    2 xfailed**. The 28 failures were not individually triaged — several are expected to depend on
    Windows paths, an installed browser or network behaviour that this sandbox does not provide.
    **The full-suite tally must be re-measured on a supported interpreter before any reliance is
    placed on it**; the curated 12-file run is the only clean result quoted as evidence.
  - `trendspyg`: 31 test files present; not executed (its `selenium` dependency is not installed and
    AUREX has no approved browser runtime).
  - `trendscope`: 67 test files present; not executed (dependency set is too large for the isolated
    environment).
- **Receipts.** Every observation produces a receipt binding provider identifier, URL, capture
  timestamp, content digest, capability version, destination actually used, and the source path that
  served it — in the style of `targeted_research.py`, and explicitly non-executable.

---

## 11. Recommended next steps, in order

1. **Decide the Reddit posture** (§3) before any adapter work. This is a policy decision for the
   owner, not a technical one, and it determines whether the keyless lane is the primary path or a
   fallback.
2. **Reimplement, do not vendor.** AUREX has Python 3.11; `last30days` requires 3.12. Adapt the
   modules listed in §4.2 against AUREX's own baseline, with provenance records and MIT attribution.
3. **First capability: `research.social_trends` / `observe`**, starting with the **free official
   feeds** — Bluesky trends, Mastodon trends, Hacker News, Google Trends RSS — because they need no
   credential and no approval, and they are stable.
4. **Encode the signal-quality taxonomy** (§5.1) as a deterministic classifier with one documented
   weight per class. This is the artefact that answers "is this an obvious marketing ploy?", and it
   is cheap to build and testable entirely offline.
5. **Add the affiliate/promo-link rule as the first Nexus engineering task** (§5.5). It is purely
   deterministic, needs no platform access, and closes the most obvious gap in the survey.
6. **Add the engagement-authenticity checks** from `creatorcheck` (§4.6) as pure scorers over
   observed engagement history — median-not-mean, like-rate floors, view-bot suspicion, Shorts
   dilution.
7. **Implement the velocity gate** from `trend-radar` (§4.8) as an independent reimplementation:
   Poisson z-score against a rolling baseline, acceleration ratio, breadth across distinct sources,
   and a hard gate before any advisory judgement.
8. **Add the per-path health mechanism** from `reddit_health.py` (§7.5), including the persisted
   `blocked` cooldown, run-scoped `throttled`, atomic state write, and the never-store-the-cookie
   rule.
9. **Only then** consider a credentialed or browser-based source, and only through ADR-0006 owner
   enrolment with an isolated session — and never for Instagram or TikTok, where no permitted route
   was found.
10. **Do not build a dashboard yet.** P4 starts with targeted research and qualified source adapters.

---

## 12. One-paragraph answer

The best code to borrow from is `mvanhorn/last30days-skill` — MIT, 89,212 stars, zero runtime
dependencies, 481 test files, and the only project surveyed that solves acquisition, scoring,
cross-source fusion, health and safety together; its library was verified importable and correct on
Python 3.11 here. The best single idea for the user's actual question — spotting a marketing push
rather than a real trend — is its seven-level signal-quality taxonomy, in which promotional content
scores zero and is skipped entirely, corroborated independently by `creatorcheck`'s median-not-mean
and like-rate-floor rules and by `trend-radar`'s requirement that a trend spread across distinct
outlets while accelerating. The decisive constraint is that Reddit's free API tier closed to new
applicants on 31 October 2026 and begins losing access on 12 January 2027, so AUREX should start
from the genuinely free official feeds — Bluesky's public trends endpoint, Mastodon's per-instance
trends API, Hacker News, Google Trends RSS — and use the keyless public-surface pattern rather than
depend on an approval that may never arrive. And one gap nobody has filled: no open-source project
in this survey detects affiliate links, promo codes or sponsored posts, so AUREX should write that
deterministic rule itself.
