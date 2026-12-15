# PR Sentinel Report

**Version:** 1\.0\.0
**Files changed:** 4
**Additions:** 5
**Deletions:** 1
**Changed lines:** 6
**Risk score:** 10.00 / 10.00
**Highest severity:** critical

## Summary

This change modifies 4 file\(s\) with 5 addition\(s\) and 1 deletion\(s\)\. PR Sentinel found 6 deterministic finding\(s\); the highest severity is critical and the risk score is 10\.00 out of 10\.00\.

## Findings

### CRITICAL: Possible secret detected in added lines\.

- **Rule:** `possible\-secret`
- **Location:** `src/pr\_sentinel/config\.py:2`
- **Message:** Added lines match a secret\-like pattern\. Treat this as a heuristic signal and verify before merging\.
- **Recommendation:** Remove the credential from the diff, rotate it if it was ever committed, and load secrets from the environment or a secret manager\.

### CRITICAL: Risky path changed\.

- **Rule:** `risky\-path`
- **Location:** `src/pr\_sentinel/config\.py`
- **Message:** This path is commonly associated with credentials, deployment, security, or release risk\.
- **Recommendation:** Require maintainer review for this path and verify that no secret values are committed\.

### HIGH: Risky path changed\.

- **Rule:** `risky\-path`
- **Location:** `\.github/workflows/ci\.yml`
- **Message:** This path is commonly associated with credentials, deployment, security, or release risk\.
- **Recommendation:** Require maintainer review for this path and verify that no secret values are committed\.

### MEDIUM: Dependency manifest changed\.

- **Rule:** `dependency\-change`
- **Location:** `pyproject\.toml`
- **Message:** Dependency manifests can change install behavior, transitive packages, and supply\-chain risk\.
- **Recommendation:** Review dependency names, versions, sources, and lockfile changes carefully\.

### MEDIUM: Missing test changes\.

- **Rule:** `missing\-tests`
- **Location:** `repository`
- **Message:** Source files changed without any test file changes\.
- **Recommendation:** Add or update tests for the changed behavior, or document why existing tests already cover it\.

### LOW: Documentation\-only file changed\.

- **Rule:** `documentation\-only`
- **Location:** `README\.md`
- **Message:** This file is documentation and usually needs a lighter review path\.
- **Recommendation:** Review for accuracy, links, and user\-facing clarity\.

## Suggested labels


- `dependencies`
- `documentation`
- `needs\-maintainer\-review`
- `needs\-tests`
- `security\-review`

## Changed files

| File | Status | Additions | Deletions | Binary |
| --- | --- | ---: | ---: | --- |
| `src/pr\_sentinel/config\.py` | modified | 1 | 1 | no |
| `pyproject\.toml` | modified | 1 | 0 | no |
| `\.github/workflows/ci\.yml` | modified | 1 | 0 | no |
| `README\.md` | modified | 2 | 0 | no |

## Release notes draft

### Summary

This change updates 4 file(s): `src/pr\_sentinel/config\.py`, `pyproject\.toml`, `\.github/workflows/ci\.yml`, `README\.md`.

### Changed files

- `src/pr\_sentinel/config\.py` (modified, +1/-1)
- `pyproject\.toml` (modified, +1/-0)
- `\.github/workflows/ci\.yml` (modified, +1/-0)
- `README\.md` (modified, +2/-0)

### Review notes

- **Critical:** Possible secret detected in added lines\.
- **Critical:** Risky path changed\.
- **High:** Risky path changed\.
- **Medium:** Dependency manifest changed\.
- **Medium:** Missing test changes\.
- **Low:** Documentation\-only file changed\.

## Safety note

Secret findings are heuristic signals. Verify credentials out of band, rotate exposed secrets, and never paste secret values into issues or pull requests.
