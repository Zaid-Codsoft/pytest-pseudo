import asyncio

from app.flow import chunks, evens, fetch_total


def test_fetch_total():
    assert asyncio.run(fetch_total([1, 2, 3])) == 6


def test_evens():
    assert list(evens(5)) == [0, 2, 4]


def test_chunks_is_iterable():
    list(chunks([1, 2]))
