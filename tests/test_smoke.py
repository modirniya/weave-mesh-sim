def test_smoke():
    import mesh
    import sim  # noqa: F401

    assert mesh.__version__ == "0.1.0"
