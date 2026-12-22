# Example plugin: multilingual hazards

A small, working [WorldNexus plugin](../../docs/plugins/README.md) to copy
from. It contributes:

- a **classifier**, `hazard-terms`, that suggests a `natural-disaster`
  subcategory (earthquake, volcanic eruption, tsunami, landslide, flood,
  wildfire, drought) for Spanish, Portuguese, French, German, Italian and
  Indonesian text, which the built-in English rules miss;
- a **map layer**, "Severe natural disasters";
- a **briefing tool**, "Repeated hazards", that points out three or more
  listed events of one hazard in one country.

Permissions: `classify_text`, `define_layers` and `analyze_events`. No network access, no
credentials, no data of its own.

## Use it

Install it into the same Python environment as the WorldNexus API and
workers, then enable it:

```bash
uv pip install ./plugins/multilingual-hazards     # or pip install
PLUGINS_ENABLED=multilingual-hazards
PLUGIN_MULTILINGUAL_HAZARDS_MIN_MATCHES=1         # optional, 1 to 10
```

`GET /api/v1/plugins` then lists it as `active`, the Global Overview offers its
layer, the analysis pipeline records its suggestions, and briefings carry its findings. A suggestion fills
in a category only when nothing else classified the text, and is marked
uncertain.

## Develop

```bash
cd plugins/multilingual-hazards
uv run pytest        # uses worldnexus.plugins.testing
uv run ruff check . && uv run ruff format --check . && uv run mypy
```

The word list is short and was checked by hand. A wrong or missing word is a
welcome first contribution; add a test sentence with it.
