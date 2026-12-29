async def fetch_total(values: list[int]) -> int:
    return sum(values)


def evens(limit: int):
    for n in range(limit):
        if n % 2 == 0:
            yield n


def chunks(items: list[int]):
    yield items[:1]
