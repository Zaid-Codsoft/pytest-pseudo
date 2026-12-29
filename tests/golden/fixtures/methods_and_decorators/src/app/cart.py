import functools


def logged(func):
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        return func(*args, **kwargs)

    return wrapper


class Cart:
    def __init__(self) -> None:
        self.items: list[float] = []

    def add(self, price: float) -> None:
        self.items.append(price)

    @property
    def size(self) -> int:
        return len(self.items)

    @staticmethod
    def tax(amount: float) -> float:
        return amount * 0.2

    @classmethod
    def with_items(cls, *prices: float) -> "Cart":
        cart = cls()
        for p in prices:
            cart.add(p)
        return cart

    @logged
    def total(self) -> float:
        return sum(self.items)
