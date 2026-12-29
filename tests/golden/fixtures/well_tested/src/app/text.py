from typing import Optional


def shout(word: str) -> str:
    return word.upper() + "!"


def first_even(numbers: list[int]) -> Optional[int]:
    for n in numbers:
        if n % 2 == 0:
            return n
    return None


def count_words(text: str) -> int:
    return len(text.split())
