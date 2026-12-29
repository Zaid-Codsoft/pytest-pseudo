import os

from app.guard import is_positive


def test_positive_or_crash():
    if not is_positive(1):
        os._exit(3)
    assert is_positive(-1) is False
