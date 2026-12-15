# Security Policy

## Supported versions

| Version | Supported |
| --- | --- |
| 1.0.x | Yes |
| < 1.0 | No |

## Reporting a vulnerability

Please report suspected vulnerabilities privately to the maintainer through GitHub Security Advisories for `kkisdevil/pr-sentinel` when available, or by opening a minimal issue that does not include exploit details or secrets.

Do not post real credentials, tokens, private keys, or production data in public issues, pull requests, logs, or discussions.

## Security model

PR Sentinel is a heuristic review aid. It does not prove that a pull request is safe or unsafe.

Important properties:

- The core CLI uses only the Python standard library.
- Deterministic analysis runs offline.
- Secret findings do not include matched secret values.
- Optional AI summaries redact secret-like values before building the prompt.
- AI summaries are disabled unless `--ai` is passed and an API key is available.
- The GitHub Action writes a report to the step summary and can post or update a pull request comment when the workflow grants `pull-requests: write`.

## Handling suspected secrets

If PR Sentinel flags a possible secret:

1. Treat the value as compromised if it was committed to Git history.
2. Rotate or revoke the credential with the provider.
3. Remove the secret from the branch and, when appropriate, rewrite history according to your organization policy.
4. Move secrets to environment variables, GitHub Actions secrets, or a dedicated secret manager.
5. Review logs and artifacts for accidental disclosure.

## Maintainer review notes

Heuristic secret detection can produce false positives and false negatives. Maintainers should combine PR Sentinel with provider secret scanning, code review, branch protection, and least-privilege workflow permissions.
