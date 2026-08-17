# Task 2: Implement validated geometry, meshing, and normalized source primitives

## Files

- Create: `experiments/common/fem_geometry.py`
- Create: `experiments/common/photon_sources.py`
- Create: `experiments/common/test_fem_geometry.py`
- Create: `experiments/common/test_photon_sources.py`

## Interfaces

```text
@dataclass(frozen=True)
class MeshBuild:
    mesh_path: Path
    mesh: skfem.MeshTri
    epsilon_basis: skfem.Basis
    epsilon_r: np.ndarray
    triangle_count: int
    material_cells: dict[str, int]
    bounds_um: tuple[float, float, float, float]

def rectangle_core(width_um: float, height_um: float, *, center=(0.0, 0.0),
                   corner_radius_um: float = 0.0) -> Polygon
def triangle_core(vertices_um: Sequence[Sequence[float]], *,
                  orientation_deg: float = 0.0,
                  corner_radius_um: float = 0.0) -> Polygon
def uniform_pair_cores(width_um: float, height_um: float,
                       edge_gap_um: float, width_mismatch_um: float = 0.0,
                       height_mismatch_um: float = 0.0) -> tuple[Polygon, Polygon]
def build_waveguide_mesh(*, cores: Mapping[str, Polygon], domain: Polygon,
                         indices: Mapping[str, float], resolutions_um: Mapping[str, float],
                         default_resolution_um: float, output_path: Path,
                         order: int) -> MeshBuild

@dataclass(frozen=True)
class VectorGaussianSource:
    sigma_x_um: float
    sigma_y_um: float
    offset_um: tuple[float, float]
    jones: tuple[complex, complex]
    phase_rad: float
    background_index: float
    integration_bounds_um: tuple[float, float, float, float]
    electric_scale: complex
    power_w: complex

    electric_xy(coords_um: np.ndarray) -> np.ndarray
    magnetic_xy(coords_um: np.ndarray) -> np.ndarray

def slab_gaussian(x_um: np.ndarray, *, sigma_um: float,
                  offset_um: float, phase_rad: float) -> np.ndarray
def vector_gaussian(*, sigma_x_um: float, sigma_y_um: float,
                    offset_um: tuple[float, float],
                    jones: tuple[complex, complex], phase_rad: float,
                    background_index: float,
                    integration_bounds_um: tuple[float, float, float, float]) -> VectorGaussianSource
normalize_forward_power(source: VectorGaussianSource,
                        tolerance: float = 1e-12) -> VectorGaussianSource
```

## Step 1: Write geometry RED tests

Assert exact rectangle area `0.198 um^2`, triangle area `0.200 um^2`, valid positive-area rounded polygons at radii `.02` and `.05`, pair edge gap `.30`, and non-overlap. Build a deliberately coarse temporary real mesh for each geometry, then assert triangle cells exist, every declared material has cells, and bounds match the requested domain. Reject self-intersecting vertices, cores outside the domain, overlapping pair cores, nonpositive resolution, path escape, and output reparse points.

## Step 2: Write source RED tests

Check slab even parity at zero offset, phase retention, 2D Jones polarization, the forward silica impedance relation `H = (n/Z0) z-hat cross E`, positive forward power over the declared finite integration bounds, and normalization error below `1e-12`. A zero Jones vector must raise `ValueError`.

## Step 3: Run RED

```powershell
& $python -m unittest discover `
  -s 'notes\07_photon_modes_waveguides_and_loss' `
  -p 'test_fem_geometry.py' -v
& $python -m unittest discover `
  -s 'notes\07_photon_modes_waveguides_and_loss' `
  -p 'test_photon_sources.py' -v
```

Expected: import errors for the two new modules.

## Step 4: Implement real geometry and source behavior

Use `OrderedDict` with cores before cladding when calling `femwell.mesh.mesh_from_OrderedDict`; write Gmsh with meshio; load with `skfem.io.meshio.from_meshio`; create `ElementTriP0` epsilon values by named subdomain. Use an inward rounded polygon construction and record its realized area; do not silently preserve the sharp-triangle area. Use `scipy.constants` for `Z0`, analytic error-function integrals over the finite rectangular bounds, and SI area conversion in the source power normalization. Evaluate the source on a plotting grid only when creating a figure; retain the analytic callable for FEM quadrature.

## Step 5: Run GREEN and regression

Run Step 3 and the canonical discovery command. Expected: all tests pass without writing outside temporary directories.

## Verification checkpoint

Inspect one temporary `.msh` in the test before cleanup and prove named material cell counts are nonzero; test cleanup must remove only its own temporary directory.
