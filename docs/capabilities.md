# AUREX capability verification

Parent 0703e782cbb06f6c08dee361988c16ad21315b3f on development/aurex. Applies ADR 0005 to the existing read-only scanner. No permission expansion or deployment.

## Scope

The immutable registry supports research.github_bounties, scan, version 1.0.0. No discovery by executable name or dynamic adapter loading. The descriptor fixes input types, result class, permission, origin, resource limits and source identities. Unknown versions and operations fail closed. Local health checks validate the existing authority, fixed query and endpoint, scanner bindings, limits, offline parser and two source hashes. They do not establish provider availability, inspect every dependency or defend against an adversary controlling the Python process.

## Independent evidence

The verifier consumes a separately governed Windows machine publication. It never writes registry values, accepts caller-selected keys or accesses a private signing key. The trust boundary requires an independent publisher and a protected machine key with no write access for the application, gateway or development workers. No enrollment, policy or ACL changes were made. Verify these prerequisites separately before operational use.

The reader uses the 64-bit HKLM SOFTWARE\AUREX\DeploymentV1 key. Verifier is a 32-byte Ed25519 public key. A request ID identifies one REG_BINARY publication with an eight-byte unsigned big-endian Unix issue time followed by the 64-byte signature over capabilities.statement. The statement includes request identity, criteria, scoped/build/measurement/verification evidence references, version and source hashes. An independent verifier must validate the underlying evidence and actual deployment before signing. A hash alone cannot establish those facts.

The publication must match on two reads and be current for less than 300 seconds, never beyond the experiment deadline. Proof is SHA256 of the canonical statement. A new statement changes proof. Missing, expired, replaced or revoked records block outstanding requests at resolution, resumption or the next start after an engineering hold. A running operation is not forcibly interrupted. Legacy requests lacking verification timestamps require fresh verification. Ordinary already-permitted scans without engineering holds retain their existing authorization checks.

## Dependency and verification

Uses the existing PyCA cryptography 51.0.1 installation with a runtime version check. Installed metadata lists Apache-2.0 OR BSD-3-Clause and https://github.com/pyca/cryptography. Local distribution RECORD SHA256 f5262665af5cd8267aea594eb133e4a6f94dbb86e97eb09a9bab06e839c556ea. This identifies installed metadata only. No wheel was downloaded or installed. Uses the library verifier instead of custom signature code or a new service.

## Windows fixed-suite evidence

Initial manifest faea1623ba8578c0249209afaefb72ff4ce334b0d191fa80771f32d57ed3f6c4 ran 188 tests with one failed nonbinary publication assertion, exit 1. The fixture had mocked the reader under test. Isolated that assertion and added two Windows reader contracts without changing implementation files.

Corrected manifest 6d942a41959d53f3bb006b864aa88de7b75881a0394f441866240fbd83a6f35d passed 190/190, exit 0. Both unsandboxed runs used separate consumed approvals with zero errors, skips, expected failures or unexpected successes and no remaining quarantine. Tests use ephemeral Ed25519 signers, simulated registry values and offline HTTP responses. No live signer, trust enrollment, deployment or commercial action was qualified.

tests/test_capabilities.py SHA256 0cdf3eb21c83880d90de8e81293397fe89c46c36b1637cb23c07243b85d02d25
src/aurex/capabilities.py SHA256 e21a3d3f934a14561a5e5b4fc4a4a9e482a3c044b7b69c2273d800e9fc939d1e
src/aurex/engineering.py SHA256 6bb343cedda3a62dab05c64c69819aec3cd13152a5d8f26136d29f6b685aef91
src/aurex/experiments.py SHA256 ee673051699f99cbe019b5716784d56b0bd47784b837b5e5dbfde1ee102da55a
