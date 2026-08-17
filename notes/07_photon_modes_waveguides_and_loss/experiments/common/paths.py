from pathlib import Path


NOTES_ROOT = Path(__file__).resolve().parents[2]
EXPERIMENTS_ROOT = NOTES_ROOT / "experiments"
ASSETS_ROOT = NOTES_ROOT / "assets" / "experiments"

_SOURCE_LOCATIONS = {
    "circular": ("ch01_single_waveguide", "circular"),
    "slab": ("ch01_single_waveguide", "slab"),
    "rectangular": ("ch01_single_waveguide", "rectangular"),
    "triangular": ("ch01_single_waveguide", "triangular"),
    "uniform_pair": ("ch02_two_waveguides", "uniform_pair"),
}


def require_within_notes(path: Path) -> Path:
    candidate = path.resolve()
    try:
        candidate.relative_to(NOTES_ROOT.resolve())
    except ValueError as error:
        raise ValueError(f"Path escapes Notes 7: {candidate}") from error
    return candidate


def experiment_source_dir(name: str) -> Path:
    try:
        chapter, directory = _SOURCE_LOCATIONS[name]
    except KeyError as error:
        raise ValueError(f"Unknown experiment directory: {name}") from error
    return require_within_notes(EXPERIMENTS_ROOT / chapter / directory)


def experiment_asset_dir(chapter: str, name: str) -> Path:
    if chapter not in {"ch01", "ch02"}:
        raise ValueError(f"Unknown asset chapter: {chapter}")
    return require_within_notes(ASSETS_ROOT / chapter / name)
