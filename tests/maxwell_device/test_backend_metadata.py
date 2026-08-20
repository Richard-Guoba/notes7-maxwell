from experiments.maxwell_device.meep_backend import solver_versions


def test_solver_versions_reads_conda_pymeep_record():
    versions = solver_versions()

    assert versions["meep"] == "1.34.0"
    assert versions["python"]
    assert versions["numpy"]
