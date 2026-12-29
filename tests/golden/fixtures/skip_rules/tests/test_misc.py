from app.misc import checked, ignored_by_comment, ignored_by_decorator


def test_all():
    ignored_by_comment(1)
    ignored_by_decorator(1)
    assert checked(2) == 10
