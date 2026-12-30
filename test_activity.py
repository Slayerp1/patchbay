import inspect, threading
import pytest
import activity as a

def test_call_with_parallel_steps():
    @a.watched(lambda r: f"got {r}")
    def tool(x: int) -> int:
        def one(i):
            with a.step("github", f"s{i}"):
                return i
        return sum(a.pmap(one, range(x), 3))
    start = max([e["id"] for e in a.read(0)], default=0)
    assert tool(4) == 6
    ev = a.read(start)
    assert len({e["call"] for e in ev}) == 1 and len(ev) == 10
    assert ev[0]["kind"] == "start" and ev[-1]["text"] == "got 6"
    assert str(inspect.signature(tool)) == "(x: int) -> int"

def test_failure_is_recorded_and_raised():
    @a.watched()
    def boom():
        raise ValueError("no")
    with pytest.raises(ValueError):
        boom()
    assert a.read(0)[-1]["ok"] == 0

def test_broken_feed_never_breaks_a_tool(monkeypatch):
    def bad(): raise a.sqlite3.OperationalError("locked")
    monkeypatch.setattr(a, "connect", bad)
    assert a.watched()(lambda: 5)() == 5

def test_many_writers():
    start = max([e["id"] for e in a.read(0)], default=0)
    f = a.watched()(lambda: None)
    ts = [threading.Thread(target=lambda: [f() for _ in range(20)]) for _ in range(6)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert len(a.read(start)) == 240
