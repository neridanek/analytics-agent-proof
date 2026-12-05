import duckdb

from aap import duck


def test_config_reads_the_thread_cap(monkeypatch):
    monkeypatch.delenv("AAP_DUCKDB_THREADS", raising=False)
    assert duck.config() == {}
    monkeypatch.setenv("AAP_DUCKDB_THREADS", "2")
    assert duck.config({"home_directory": "/tmp"}) == {"threads": 2, "home_directory": "/tmp"}
    con = duckdb.connect(":memory:", config=duck.config())
    assert con.execute("SELECT current_setting('threads')").fetchone()[0] == 2
