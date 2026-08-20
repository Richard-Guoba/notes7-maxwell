"""Machine-readable capabilities for the cross-section mode workflow."""

from __future__ import annotations

from copy import deepcopy


_GEOMETRIES = {
    "rectangular": "one homogeneous rectangular region",
    "circular": "polygonal approximation of one circular region",
    "elliptical": "polygonal approximation of one elliptical region",
    "polygonal": "one simple user-supplied polygon",
    "slot": "two disjoint homogeneous rectangular rails",
    "ridge": "union of a slab and centered ridge of one material",
    "multi_region": "multiple named, non-overlapping isotropic regions",
}


def capability_report() -> dict:
    """Return a stable, JSON-compatible report without importing FEMWELL."""
    return deepcopy(
        {
            "schema_version": 1,
            "backend": "femwell",
            "backend_requirement": "femwell 0.1.12 through the maxwell-2d environment",
            "geometries": {
                name: {"supported": True, "representation": description}
                for name, description in _GEOMETRIES.items()
            },
            "outputs": {
                name: {"supported": True}
                for name in (
                    "effective_index",
                    "propagation_constant",
                    "mode_fields",
                    "confinement_factor",
                    "effective_area",
                    "polarization_fraction",
                )
            },
            "limitations": [
                "isotropic, nondispersive scalar refractive indices only",
                "multi-region polygons must not overlap",
                "open boundaries are approximated by a finite Dirichlet cladding box",
                "circular and elliptical boundaries are polygonalized before meshing",
                "Psi is not produced; it requires a separate source-weighted normalized reconstruction",
                "no anisotropic, dispersive, absorbing, leaky, or PML-normalized mode contract",
            ],
        }
    )


def supported_geometry_kinds() -> frozenset[str]:
    return frozenset(_GEOMETRIES)
