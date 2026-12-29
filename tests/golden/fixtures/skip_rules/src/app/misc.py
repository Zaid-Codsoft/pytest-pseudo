import abc

from pytest_pseudo import pseudo_skip


def ignored_by_comment(x: int) -> int:  # pseudo: skip
    return x * 3


@pseudo_skip
def ignored_by_decorator(x: int) -> int:
    return x * 4


def already_trivial() -> None:
    pass


class Base(abc.ABC):
    @abc.abstractmethod
    def run(self) -> int:
        raise NotImplementedError

    def __repr__(self) -> str:
        return "Base()"


def checked(x: int) -> int:
    return x * 5
