# Contributing to WorldNexus

Thank you for helping build WorldNexus. This guide explains how to propose
changes and what reviewers look for. By participating you agree to follow the
[Code of Conduct](CODE_OF_CONDUCT.md).

## Before you start

1. Read [CLAUDE.md](CLAUDE.md). It holds the project-wide engineering rules
   and applies to human and AI contributors alike.
2. Skim the [architecture](docs/architecture/ARCHITECTURE.md) and the
   [roadmap](docs/roadmap.md). We build only what the current phase needs.
3. For anything larger than a small fix, open an issue first so the approach
   can be agreed before you invest time.

## Ways to contribute

- Report bugs and propose features through GitHub issues (forms provided).
- Improve documentation: unclear steps, missing explanations, typos.
- Propose and document a new public data source (see below).
- Build a plugin (a provider, classifier or map layer) that lives in its own
  package: [docs/plugins/contributor-guide.md](docs/plugins/contributor-guide.md).
- Pick up issues labelled `good first issue` or `help wanted`; the current
  list of starter tasks is in [docs/community](docs/community/README.md#good-first-issues).
- Answer questions in Discussions.

Questions are welcome. See [docs/community](docs/community/README.md) for
where to ask.

## Your first contribution

1. Get the project running: [docs/development.md](docs/development.md)
   (Docker and `make` are all you need). If something fails, check
   [troubleshooting](docs/troubleshooting.md).
2. Pick an issue and comment that you are taking it.
3. Create a branch, make the change, and add or update tests.
4. Run the checks for what you touched: `make lint` and `make test`
   (backend only: `make test-api`; frontend only: `make test-web`). If you
   changed an API response, run `make api-client` and commit the result.
5. Open a pull request using the template and paste the commands you ran and
   their output.

Never commit your `.env` file; add any new configuration variable to
`.env.example` with a safe placeholder value ([configuration](docs/configuration.md)).

## Workflow

1. Fork the repository (or create a branch if you have write access).
2. Name your branch by type: `feat/…`, `fix/…`, `docs/…`, `chore/…`, `refactor/…`, `test/…`.
3. Make focused commits using [Conventional Commits](https://www.conventionalcommits.org/):
   `feat(events): add bounding-box filter`.
4. Sign off every commit (Developer Certificate of Origin):
   `git commit -s`. This adds `Signed-off-by: Your Name <you@example.com>` and
   certifies you have the right to submit the work under the project license
   (see https://developercertificate.org/).
5. Open a pull request using the template. Keep it to one concern.

## Pull request checklist

- [ ] Follows the module boundaries and layering rules in CLAUDE.md.
- [ ] Code is fully typed (mypy strict / TypeScript strict).
- [ ] Tests added or updated, and **actually run**. Paste the commands and results.
- [ ] Documentation updated in the same PR (README, architecture "implemented"
      markers, `.env.example`, roadmap) where behavior or structure changed.
- [ ] New runtime dependency, process, data store or boundary change? Include an ADR.
- [ ] No credentials, tokens or personal data anywhere in the diff.
- [ ] No fabricated or simulated real-world data.

## Adding a data source

Before any connector code is reviewed:

1. Create `docs/data-sources/<source-slug>.md` from the template in
   [docs/data-sources/README.md](docs/data-sources/README.md), covering the
   license, terms of use, attribution requirements, rate limits and whether
   storage and redistribution are permitted.
2. Only sources whose terms allow our use are accepted.
3. Contract tests use **recorded real responses**, with the capture date and
   URL noted beside the fixture. Never handcraft "realistic" data.
4. Write the provider on the provider framework: see
   [docs/providers.md](docs/providers.md) for the step-by-step guide.

## Architecture decisions

Significant decisions are recorded as ADRs in [docs/decisions](docs/decisions/README.md).
To propose one, copy `0000-template.md` to the next number, set status
`Proposed`, and open a PR for discussion.

## Reviews

Maintainers aim to give a first response within a week. Reviews focus on
correctness, data integrity, security, boundaries, tests and docs. Be patient
and kind; everyone here is a volunteer.

## License

By contributing, you agree that your contributions are licensed under the
[Apache License 2.0](LICENSE).
