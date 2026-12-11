import mecs


def test_package_exposes_version():
    assert mecs.__version__ == "0.1.0"
