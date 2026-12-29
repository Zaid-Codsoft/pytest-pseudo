from app.steps import next_step


def test_counts_down():
    n, steps = 5, 0
    while n:
        n = next_step(n)
        steps += 1
    assert steps == 5
