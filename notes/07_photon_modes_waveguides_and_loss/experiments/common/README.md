# Common experiment paths

`experiments.common.paths` defines the canonical Notes 7 locations used by
experiment source and asset code:

- `NOTES_ROOT`: the Notes 7 directory.
- `EXPERIMENTS_ROOT`: `NOTES_ROOT / "experiments"`.
- `ASSETS_ROOT`: `NOTES_ROOT / "assets" / "experiments"`.
- `experiment_source_dir(name)`: returns the canonical source directory for a
  known experiment name.
- `experiment_asset_dir(chapter, name)`: returns an asset directory for
  chapter `ch01` or `ch02`.
- `require_within_notes(path)`: resolves and validates a path under
  `NOTES_ROOT`.

All returned paths are checked by `require_within_notes`; paths that escape the
Notes 7 directory are rejected with `ValueError`.
