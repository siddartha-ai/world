# Community

WorldNexus is built in the open and welcomes contributors of every
experience level. Everyone taking part follows the
[Code of Conduct](../../CODE_OF_CONDUCT.md).

## Where to go

| You want to | Go to |
|---|---|
| Ask how something works, get help installing | GitHub Discussions → **Q&A** (see below) |
| Suggest an idea that needs discussion first | GitHub Discussions → **Ideas** |
| Report a bug with steps to reproduce | [Issues → Bug report](https://github.com/siddartha-ai/world/issues/new/choose) |
| Propose a new data source | [Issues → New data source](https://github.com/siddartha-ai/world/issues/new/choose) |
| Report a security vulnerability | Privately, as described in [SECURITY.md](../../SECURITY.md). Never in public |
| Contribute code or docs | [CONTRIBUTING.md](../../CONTRIBUTING.md) |

## Asking questions

Use GitHub Discussions for questions, ideas and showing what you built. It
keeps answers searchable for the next person, and issues stay a list of work
to do. Before asking, check [troubleshooting](../troubleshooting.md) and the
[docs index](../README.md).

A good question includes what you ran, what you expected, what happened
(the exact message) and your commit or version. Remove secrets, tokens and
personal data from logs.

### Discussion categories

Maintainers set these up when Discussions is enabled:

| Category | Format | For |
|---|---|---|
| Announcements | Announcement (maintainers post) | Releases and important changes |
| Q&A | Question and answer | Help with installing, configuring and using WorldNexus |
| Ideas | Open discussion | Features and data sources to discuss before an issue |
| Show and tell | Open discussion | Deployments, integrations, MCP and SDK uses |
| Data sources | Open discussion | Licensing and terms questions about candidate sources |

Mark the answer that solved your Q&A question, so others can find it. When an
idea is agreed, a maintainer opens an issue for it and links the discussion.

## Labels

Defined in [`.github/labels.yml`](../../.github/labels.yml).

| Label | Meaning |
|---|---|
| `good first issue` | Small, well-described, with pointers to the code. Good for a first PR |
| `help wanted` | Maintainers would welcome a contribution; may be larger |
| `needs triage` | New, not yet reviewed by a maintainer |
| `bug`, `enhancement`, `documentation` | Kind of change |
| `data source` | A new or changed external data source |
| `accessibility` | Keyboard, screen reader, contrast or motion |
| `area: api`, `area: web`, `area: pipeline`, `area: deployment` | Where in the code |
| `question`, `duplicate`, `invalid`, `wontfix` | Closing reasons |

Comment on an issue to say you are working on it, so nobody duplicates the
effort. If you stop, say so; it is completely fine.

## Good first issues

Real gaps in the project today, each small enough for a first contribution.
Maintainers open them as issues with the `good first issue` label.

1. **Record real USGS earthquake fixtures.** The USGS connector's contract
   tests use a labelled synthetic feed because the machine that built it could
   not reach `earthquake.usgs.gov`. Run `make record-fixtures` on a networked
   machine, check the capture notes, and replace the synthetic file
   ([usgs-earthquakes.md](../data-sources/usgs-earthquakes.md),
   `apps/api/tests/fixtures/usgs-earthquakes/README.md`). Area: pipeline.
2. **Record real Open-Meteo fixtures.** The same for
   [open-meteo.md](../data-sources/open-meteo.md). Area: pipeline.
3. **Run the end-to-end journeys in Firefox.** `e2e/playwright.config.ts` has
   only a Chromium project; add Firefox and fix anything browser-specific
   ([testing.md](../testing.md), "Not covered yet"). Area: web.
4. **Phone-sized end-to-end checks.** Add a mobile viewport project for the
   dashboard and explorer journeys. Area: web, accessibility.
5. **Faster frontend tests.** Vitest reports that creating a jsdom environment
   per file takes about 40% of the run; try `pool: "vmThreads"` in
   `apps/web/vite.config.ts` and keep every test passing. Area: web.

Larger items that need a design first are labelled `help wanted`, for
example a continuous integration workflow (the repository has none yet) or a
new domain such as maritime or cyber intelligence (see the
[roadmap](../roadmap.md)).
