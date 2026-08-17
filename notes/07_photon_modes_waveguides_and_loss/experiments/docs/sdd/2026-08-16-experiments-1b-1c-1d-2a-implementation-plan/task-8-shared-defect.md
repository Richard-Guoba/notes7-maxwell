# Task 8 shared mesh compatibility defect

Before changing `experiments/common/fem_geometry.py`, its complete normalized
text was copied to `snapshots/task-8-shared-fix-before/fem_geometry.py`.

The sharp triangular FEM mesh round-tripped through the common default Gmsh
writer, but the shared inward-rounded triangle at radii `0.02` and `0.05 um`
failed deterministically when meshio reread the generated Gmsh 4.1 file:
`KeyError(np.int32(1))`. Inspection before writing showed valid polygons,
positive material cells, and named `core`/`cladding` physical groups. Writing
the same in-memory FEMWELL mesh with meshio's explicit `gmsh22` format then
rereading it preserved both named materials and all cells at both radii.

The approved minimal compatibility change is an explicit validated writer
format argument on `build_waveguide_mesh`, defaulting to the existing `gmsh`
behavior for every current caller. Experiment 1D alone requests `gmsh22`.
