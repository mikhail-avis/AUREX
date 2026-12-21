# Synthetic session fixture for ADR 0006

Parent e18597ee7d83cce3236f39803f9e70f627cc2203 on development/aurex. This is the API-level fixture for the authenticated web milestone. No browser, remote service, real account or protected live capability is enabled.

## Boundary

Fixture accepts only alpha and beta. The in-memory Site creates synthetic session cookies, remembers only digests and never accepts a supplied credential. Only POST /enroll and GET /inbox at https://fixture.invalid are built. Every request must pass method, host and destination checks. No redirects or ambient environment proxies. HTTPX MockTransport handles all requests in-process. See https://www.python-httpx.org/advanced/transports/#mock-transports.

State lives in an isolated SQLite database in a caller-owned test directory. Windows user-scope DPAPI binds the sealed bytes to fixture version, origin and account using optional entropy. DPAPI is not a boundary against code running as the same Windows identity. See https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata. Session reuse requires the same synthetic issuer. Replacement of the issuer invalidates the old session.

No more than three reads per synthetic enrollment or 60 seconds. Reject clock rollback and expired sessions. A pending record is committed before dispatch. Interrupted operations require explicit fixture reset. No automatic retry or login. Reset removes that account's row and in-memory issuer reference. This is single-process test code, with no cross-process worker management or secure-erasure guarantee. Raw data never belongs in diagnostics. Only status, a bounded count or a fixed reason is returned.

## Dependency review

Reused installed HTTPX 0.28.1 (BSD-3-Clause, local RECORD SHA256 85160f4e8b958f3a0b84a2d9693692f3d79e303efd8f51bc2d97dafdf5eb923c) and pywin32 312 (local RECORD SHA256 1609ed5d30a2cf23ac7e07bc4465d4277bb41ff5bd102f793d0118fd467e71f6). These are installed metadata identities, not wheel verification. Preserve individual pywin32 licence notices before redistribution. See https://pypi.org/project/pywin32/312/ and https://pypi.org/project/httpx/0.28.1/.

No Playwright or Selenium package found in the AUREX environment. Existing desktop browsers were not launched. Browser automation requires an approved runtime and matching browser revision, isolated temporary profile, restricted egress, bounded process tree, measured startup, RAM and cleanup, including forced interruption. Check https://playwright.dev/python/docs/browsers before selecting a revision. Do not use an owner's profile. A local fixture pass does not grant platform access.

## Acceptance

Windows fixed suite 201/201 passed including eleven new offline tests. Exit 0, zero failures, errors, skips, expected failures or unexpected successes. V4.1 one-use approval consumed, unsandboxed, no quarantine observed. Manifest b9b5f131d602a7376b2d65c970261760b3ad7534e3955bf949d2af16e4765d19. No production deployment or spending.

tests/test_browser_fixture.py SHA256 bf8e64c307bd7f4d1fbe6071d208a65bc379af0dc476d721ee98f42d1f38a305
src/aurex/browser_fixture.py SHA256 6372a89ae00bcd834686c6b40b9dada12c652502b3ddecb36837ad2554cd9409
