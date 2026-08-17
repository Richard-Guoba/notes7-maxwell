"""Backend-neutral Maxwell result visualizations."""

from .fields_2d import ArtifactRecord, render_2d

__all__ = ["ArtifactRecord", "export_3d", "render_2d"]


def __getattr__(name: str):
    """Load the optional DOLFINx renderer only when it is explicitly used."""
    if name == "export_3d":
        from .fields_3d import export_3d

        return export_3d
    raise AttributeError(name)
