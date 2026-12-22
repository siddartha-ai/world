# Writing a WorldNexus plugin

This guide takes you from an empty folder to a tested plugin. Read
[how plugins work](README.md) first; the design is
[ADR-0038](../decisions/0038-plugin-system.md). The working example to copy
from is [`plugins/multilingual-hazards`](../../plugins/multilingual-hazards/).

## 1. Choose what to contribute

| You want to… | Contribute | Permission |
|---|---|---|
| bring in data from a new public source | a data provider | `ingest_events`, `network` |
| recognise categories the built-in rules miss | a classifier | `classify_text` |
| give users a ready-made view of the map | a map layer | `define_layers` |
| point something out about the events of a briefing | a briefing tool | `analyze_events` |

Ask only for what you use. Operators see your permissions before enabling you.

## 2. Lay out the package

```
my-plugin/
├── pyproject.toml
├── README.md                 # what it does, permissions, PLUGIN_<ID>_* variables
├── src/worldnexus_plugin_my_plugin/
│   ├── __init__.py           # defines PLUGIN
│   └── py.typed
└── tests/test_plugin.py
```

In `pyproject.toml`, depend on the server and declare the entry point. Its
name is your plugin id: lower case letters, digits and hyphens, 2 to 40
characters.

```toml
[project]
name = "worldnexus-plugin-my-plugin"
version = "0.1.0"
dependencies = ["worldnexus>=0.1,<1"]

[project.entry-points."worldnexus.plugins"]
my-plugin = "worldnexus_plugin_my_plugin:PLUGIN"
```

Inside this repository, point `worldnexus` at `../../apps/api` with
`[tool.uv.sources]`, as the example does.

## 3. Write the manifest and `contribute`

Import only from `worldnexus.plugins` (and, for providers,
`worldnexus.modules.sources`). Everything else is internal and may change
without notice.

```python
from pydantic import Field
from worldnexus.plugins import (
    CategorySuggestion, ClassifierInput, Contributions, LayerSpec,
    Permission, Plugin, PluginManifest, PluginSettings,
)

class Settings(PluginSettings):          # read from PLUGIN_MY_PLUGIN_*
    threshold: int = Field(default=2, ge=1, le=10)

class MyClassifier:
    name = "my-classifier"               # unique within the plugin
    version = "1"                        # bump when answers can change

    def __init__(self, threshold: int) -> None:
        self.threshold = threshold

    def classify(self, item: ClassifierInput) -> CategorySuggestion | None:
        ...                              # pure: no I/O, no global state
        return None                      # "no opinion" is always allowed

def contribute(settings: PluginSettings) -> Contributions:
    assert isinstance(settings, Settings)
    return Contributions(classifiers=(MyClassifier(settings.threshold),))

PLUGIN = Plugin(
    manifest=PluginManifest(
        id="my-plugin",
        name="My plugin",
        version="0.1.0",
        description="What it does, in one or two sentences.",
        authors=("Your Name",),
        license="Apache-2.0",
        api_version="1.0",               # the oldest plugin API you need
        permissions=frozenset({Permission.CLASSIFY_TEXT}),
    ),
    settings_model=Settings,
    contribute=contribute,
)
```

Rules the server enforces:

- `contribute` is called once at start-up; do setup there, not at import time.
  If it raises, the plugin is marked `failed`.
- A classifier receives at most 20,000 characters and returns a
  `CategorySuggestion` (category and optional subcategory from the
  [taxonomy](../architecture/canonical-events.md), confidence 0 to 1, a short
  rationale) or `None`. Anything else, or an exception, counts as a failure;
  five in a row switch it off.
- Suggestions only fill an empty classification, capped at 0.60 confidence and
  marked uncertain. Be honest with confidence: return `None` rather than
  guess, and never invent facts the text does not contain (ADR-0010).
- A layer is data: `LayerSpec(id, title, description, categories, severities)`.
- A briefing tool (plugin API 1.1) has a `name`, `version`, `title` and
  `analyze(briefing) -> Sequence[Finding]`. It gets at most 50 events, returns
  at most five findings, each with the ids of the events it rests on, and has
  one second. Say what you counted; do not claim a cause (ADR-0010).
- Settings come only from `PLUGIN_<ID>_*`. Declare secrets as `SecretStr` and
  never log them.

## 4. Adding a data provider

A provider is a normal [`BaseProvider`](../providers.md) subclass. In a plugin
it also needs:

- a slug equal to the plugin id or starting with `<id>-`;
- `allowed_hosts` that are all in the manifest's `network_hosts`, and the
  `network` and `ingest_events` permissions;
- documentation before release: licence, terms, attribution and rate limits,
  in your README or a `docs/` page (CLAUDE.md §2.7), and the source's own
  terms respected;
- contract tests with **recorded real responses**, never invented data
  (ADR-0010).

```python
Contributions(providers=(MySourceProvider,))
```

Operators enable it with `PROVIDER_<SLUG>_ENABLED=true` on top of
`PLUGINS_ENABLED`.

## 5. Test with the kit

`worldnexus.plugins.testing` loads your plugin through the server's own checks:

```python
from worldnexus.plugins.testing import assert_plugin_valid, classify, load_plugin
from worldnexus_plugin_my_plugin import PLUGIN

def test_valid():
    assert_plugin_valid(PLUGIN)          # gates, taxonomy, sample texts

def test_answer():
    found = classify(PLUGIN, "FIXTURE: a sentence your classifier should recognise")
    assert found is not None and found.category == "natural-disaster"

def test_configuration():
    _host, status = load_plugin(PLUGIN, {"PLUGIN_MY_PLUGIN_THRESHOLD": "0"})
    assert status.state.value == "failed"
```

For a briefing tool, build SYNTHETIC events with `sample_event` and run it with
`analyze`:

```python
from worldnexus.plugins.testing import analyze, sample_event

def test_tool():
    findings = analyze(PLUGIN, [sample_event(n, country_codes=("XA",)) for n in (1, 2, 3)])
    assert len(findings) == 1
```

Label test sentences you write as `FIXTURE`. Run your checks with
`uv run pytest`, `uv run ruff check .` and `uv run mypy`. For a plugin in this
repository's `plugins/` folder, `make test-plugins PLUGIN=my-plugin` and
`make lint-plugins PLUGIN=my-plugin` run them in the API container.

## 6. Try it on a running server

The quickest way is the API's own environment on your machine, with the
database and Redis from `make dev` running and `DATABASE_URL` / `REDIS_URL`
exported to reach them on localhost:

```bash
cd apps/api
uv pip install -e ../../plugins/my-plugin
PLUGINS_ENABLED=my-plugin uv run uvicorn worldnexus.main:create_app --factory --port 8001
curl -s localhost:8001/api/v1/plugins
```

For the compose stack, build an API image that installs your plugin and set
`PLUGINS_ENABLED` in `.env`.

## 7. Publish

- Version your plugin with semantic versioning and keep `api_version` at the
  oldest plugin API you support.
- Put permissions, variables and (for providers) the source's terms in your
  README.
- To list it in this repository's docs or add it under `plugins/`, open a pull
  request ([CONTRIBUTING.md](../../CONTRIBUTING.md)).
