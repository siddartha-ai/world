# Security Policy

## Supported versions

WorldNexus has not made a release yet. Until version 1.0, only the latest
commit on the `main` branch receives security fixes.

| Version | Supported |
|---|---|
| `main` (unreleased) | Yes |

## Reporting a vulnerability

**Please do not report security vulnerabilities through public GitHub issues,
discussions or pull requests.**

Report privately through GitHub's private vulnerability reporting:
go to the repository's **Security** tab and choose **Report a vulnerability**.

> Maintainer TODO: the repository is public, and *Private vulnerability
> reporting* was still off on 2026-12-19 (audit finding WN-SEC-14). Enable it in
> Settings → Code security. Until then, open an issue asking a maintainer for a
> private contact, without any details of the vulnerability.

Please include:

- The type of issue (for example SSRF, injection, XSS, credential exposure).
- The affected file paths, endpoints or components, and the commit or version.
- Step-by-step reproduction instructions and any proof-of-concept code.
- The impact as you understand it.

## What to expect

- Acknowledgement within **5 business days**.
- An initial assessment and severity estimate within **10 business days**.
- Regular updates until the issue is resolved.
- Credit in the advisory once fixed, unless you prefer to stay anonymous.

We ask that you give us a reasonable time to fix the issue before public
disclosure, and that you do not access data that is not yours, degrade the
service for others, or run automated scans against infrastructure you do not own.

## Scope notes

WorldNexus ingests content from third-party sources. Of particular interest:

- Server-side request forgery through source URLs or redirects.
- Injection or stored XSS via ingested feed content.
- Leakage of credentials (source API keys, AI provider keys, database URLs).
- Prompt injection in ingested content that affects AI analysis output or
  causes it to misattribute sources.

Vulnerabilities in the third-party data sources themselves should be
reported to those providers.

The API, the web app, the MCP server (`apps/mcp`), the SDKs and CLI (`sdks/`)
and the Docker/Compose files in this repository are in scope.

## Security reviews

- [December 2026 audit](docs/security/audit-2026-12.md): severity-ranked
  findings, what was fixed (each with a regression test), open items and
  accepted risks, and the tools used. It is an internal review by the project,
  **not a certification or a guarantee** that WorldNexus is free of
  vulnerabilities.

Open items to resolve before running WorldNexus in production (details in the
audit): a least-privilege database role (WN-SEC-06), non-root production images
(WN-SEC-07), Redis authentication (WN-SEC-08) and trusted-proxy configuration
for rate limiting (WN-SEC-09).

## Practices

- No credentials are stored in the repository; configuration comes from
  environment variables (see [ADR-0011](docs/decisions/0011-configuration-and-secrets.md)).
  API keys are stored only as hashes; the admin token is compared in constant
  time.
- Content from external sources is treated as untrusted: bounded, validated,
  never rendered as HTML, stripped of control characters in the CLI, and marked
  as data in AI prompts and MCP results.
- Request bodies are size-limited and every public route is rate-limited.
- Dependencies are pinned through lockfiles. `make audit` runs Bandit,
  pip-audit, pnpm audit and Gitleaks (pinned versions; needs internet).
  GitHub Actions runs it on every pull request, on `main` and weekly
  (`.github/workflows/audit.yml`).
- Security fixes ship with regression tests
  (`apps/api/tests/unit/test_security_regressions.py`,
  `apps/web/tests/security.test.ts`).
