from app.calc import add


def test_add_broken():
    assert add(1, 1) == 3


def test_add_runs():
    add(1, 2)
