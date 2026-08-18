"""Descriptor-relative publication for the established 2D plot inventory."""

from __future__ import annotations

from io import BytesIO

import matplotlib.pyplot as plt

from ..artifacts.path_safety import OwnedDirectory
from ..model import BackendResult
from .fields_2d import ArtifactRecord, _figures, _INVENTORY


def render_2d_owned(
    result: BackendResult, output: OwnedDirectory
) -> tuple[ArtifactRecord, ...]:
    """Render PNG bytes in memory and publish them relative to one retained fd."""
    for name in _INVENTORY:
        if output.exists(name):
            raise FileExistsError(f"refusing to overwrite plot: {name}")

    for name, factory in _figures(result).items():
        figure = factory()
        try:
            encoded = BytesIO()
            figure.savefig(
                encoded,
                format="png",
                dpi=160,
                metadata={"Description": _INVENTORY[name][0]},
            )
            output.write_new_atomic(name, encoded.getvalue())
        finally:
            plt.close(figure)

    return tuple(
        ArtifactRecord(
            path=output.path / name,
            physical_meaning=description,
            units=units,
        )
        for name, (description, units) in _INVENTORY.items()
    )
