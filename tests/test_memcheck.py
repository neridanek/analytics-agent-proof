import pytest

from aap import memcheck

GB = 1024**3
DARWIN = {
    ("memory_pressure",): "System-wide memory free percentage: 16%\n",
    ("sysctl", "-n", "hw.memsize"): str(16 * GB),
    ("sysctl", "-n", "vm.swapusage"): "total = 11264.00M  used = 10240.00M  free = 1024.00M  (encrypted)\n",
}


def gguf(tmp_path, size=5 * GB):
    p = tmp_path / "m.gguf"
    with open(p, "wb") as f:
        f.truncate(size)
    return str(p)


def test_darwin_reading_from_fake_commands():
    free, swap = memcheck.read_darwin(lambda *c: DARWIN[c])
    assert free == pytest.approx(0.16 * 16 * GB)
    assert swap == pytest.approx(10240 / 11264)


def test_darwin_unreadable_gives_none():
    def broken(*c):
        raise OSError("no such command")
    assert memcheck.read_darwin(broken) == (None, None)


def test_linux_reading(tmp_path):
    p = tmp_path / "meminfo"
    p.write_text("MemAvailable:    8388608 kB\nSwapTotal:   1000 kB\nSwapFree:   250 kB\n")
    free, swap = memcheck.read_linux(str(p))
    assert free == 8 * GB and swap == 0.75


def test_blocks_on_low_free_memory(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("AAP_SKIP_MEMCHECK", raising=False)
    assert memcheck.main(["--gguf", gguf(tmp_path)], reader=lambda: (6 * GB, 0.1)) == 1  # needs 6.5 GB
    assert "free memory 6.0 GB is below 6.5 GB" in capsys.readouterr().err


def test_blocks_on_swap(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("AAP_SKIP_MEMCHECK", raising=False)
    assert memcheck.main(["--gguf", gguf(tmp_path)], reader=lambda: (12 * GB, 0.9)) == 1
    assert "swap is 90% used" in capsys.readouterr().err


def test_passes_with_room(tmp_path, monkeypatch):
    monkeypatch.delenv("AAP_SKIP_MEMCHECK", raising=False)
    assert memcheck.main(["--gguf", gguf(tmp_path)], reader=lambda: (7 * GB, 0.5)) == 0


def test_unknown_reading_warns_but_does_not_block(tmp_path, capsys, monkeypatch):
    monkeypatch.delenv("AAP_SKIP_MEMCHECK", raising=False)
    assert memcheck.main(["--gguf", gguf(tmp_path)], reader=lambda: (None, None)) == 0
    assert capsys.readouterr().err.count("warning") == 2


def test_skip_variable(tmp_path, monkeypatch):
    monkeypatch.setenv("AAP_SKIP_MEMCHECK", "1")
    assert memcheck.main(["--gguf", gguf(tmp_path)], reader=lambda: (0, 1.0)) == 0
