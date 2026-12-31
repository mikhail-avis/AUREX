# AUREX coverage archive — 1 January 2027 (Brisbane)
 
Baseline and sole authoritative development trunk: `development/aurex`, `f46713096b2f99c1cc1a0dc89e5696e3994e66b2`. Local checkout and private GitHub trunk were confirmed identical and clean before this archival operation.

This branch is an evidence archive, not another development trunk. No candidate is integrated, enabled, installed, deployed, or declared qualified by this commit. Review and rebase candidates against the authoritative trunk with normal ownership and acceptance gates. Do not apply both an original candidate and its derivative reviewer patch. Original candidate files have a .txt suffix so discovery cannot execute them accidentally.

## Accepted implementation evidence already on development/aurex
- `f96613d`: critical Nexus dispatch cap; historical 419/419 passing for exact scheduler/test bytes.
- `5cf9899`: documented two-critical cap and weighting constraint.
- `7de6421`: checkout LF rule; 107/107 Python blobs preserved.
- `a9c4695`: P2.3 Windows native restart qualification passed at 7de6421; both cleanup sessions verified; pending Venture work completed exactly once, completed Nexus accounting unchanged.
- `f467130`: P2.4 Valuer fixture 1/1 independently reviewed; fixture evidence only.
- P2.4 native Valuer candidate separately passed in scratch at f467130, with cleanup verified; two frozen candidate files and matching receipt hashes preserved below. Integration remains gated.
- P2.5 post-start revocation regression remains scratch-only. Its exact observed diff is stored under pending; cannot claim passing or fix accepted.

## Nemotron / Omega supervised work
Final day scorecard: 17 candidate attempts, 10 ready for review, seven rejected, 32 independently passing candidate tests, eight verified read-only gaps; AUD 0. Original candidates include overlaps with existing tests; 32 is a candidate-test count, not a net coverage percentage. Some corrections were guided/reviewer-edited. No live changes. Detailed review records and exact ten original files are included.
 
## Stronger independent integration candidates (still unmerged)
| Exact patch | Focused suite | Mutation detections |
|---|---:|---:|
| reviewer/broker.patch | 15/15 | 2 |
| reviewer/pid.patch | 7/7 synthetic, native excluded | 3 |
| reviewer/assessment.patch | 9/9 | 2 |
| reviewer/prompt.patch | 16/16 | 4 |
| reviewer/omega.patch | 9/9 | 6 |

These results overlap the original model candidates. Do not add them to the 32 as unique tests. Mutation failures were expected in isolated modified copies. No broader suite was run during archival. See reviewer/run-summary.json.

## Copilot
Day shift: 8 jobs, 7 review candidates, 1 audit; 16 new synthetic tests and 3 mutation checks reported by Copilot, not independently qualified on Windows. Included usage only, AUD 0 additional. [Original Copilot task and exports A–H](https://github.com/mikhail-avis/AUREX/tasks/02529962-8c9b-42cf-aceb-1c3b9df963fd). Initial scheduler and accounting diffs supplied by the owner are transcribed under copilot; later handoff retry patch is only reported, not fully retrieved. Cloud-only exports not physically present on GAMINGPC are linked rather than claimed as copied.

## Codex / ExileLab compatibility
Security work in a separate gateway scratch project: publisher runtime files 854/854 matched; DLL startup validation components and independent synthetic checks preserved locally; compile-only no link/native activation. Locked evidence directory was created and verified; review of receipt retention and administrator-controlled staging remain outstanding. No protected installation, activation, or AUREX runtime integration is implied. Gateway source, protected receipts, runtime SQLite databases, credentials, logs and private user paths are intentionally not copied into this Git archive. The local evidence remains in place. 

## Continuation
Review the exact candidate files, prioritize core roadmap/qualification, reconcile duplicates and unresolved revocation, and independently test against the current baseline before integrating any code. Preserve existing owner approval gates; no paid services authorized.
