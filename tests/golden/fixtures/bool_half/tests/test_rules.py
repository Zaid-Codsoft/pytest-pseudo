from app.rules import is_adult


def test_adult():
    assert is_adult(30)
