from app.cart import Cart


def test_size_and_add():
    cart = Cart.with_items(1.0, 2.0)
    assert cart.size == 2


def test_tax_runs():
    assert Cart.tax(10.0) is not None


def test_total():
    assert Cart.with_items(1.0, 2.0).total() == 3.0
