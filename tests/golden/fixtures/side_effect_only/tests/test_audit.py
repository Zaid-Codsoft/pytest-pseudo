from app.audit import record, record_checked


def test_record_runs():
    record([], "login")


def test_record_checked():
    log = []
    record_checked(log, "login")
    assert log == ["login"]
