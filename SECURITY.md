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

> Maintainer TODO: enable *Private vulnerability reporting* in the repository
> settings (Settings → Code security) before the repository is made public.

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

## Practices

- No credentials are stored in the repository; configuration comes from
  environment variables (see [ADR-0011](docs/decisions/0011-configuration-and-secrets.md)).
- Dependencies are pinned through lockfiles; dependency and secret scanning
  will run in CI from Phase 1.
