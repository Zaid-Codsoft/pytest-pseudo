from app.text import count_words, first_even, shout


def test_shout():
    assert shout("hi") == "HI!"


def test_first_even():
    assert first_even([1, 3, 4, 6]) == 4
    assert first_even([1, 3]) is None


def test_count_words():
    assert count_words("a b c") == 3
