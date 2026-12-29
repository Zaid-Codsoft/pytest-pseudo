from app.money import apply_discount


def test_returns_a_float():
    assert isinstance(apply_discount(100.0, 10.0), float)
