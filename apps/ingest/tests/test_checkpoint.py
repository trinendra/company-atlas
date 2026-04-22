from company_atlas_ingest.checkpoint import Checkpoint


def test_load_empty(tmp_path):
    cp = Checkpoint(tmp_path / "cp.json")
    assert cp.load() == {}


def test_save_and_load(tmp_path):
    cp = Checkpoint(tmp_path / "cp.json")
    cp.save({"last_row_index": 42, "ok": 40, "failed": 2})
    assert cp.load() == {"last_row_index": 42, "ok": 40, "failed": 2}


def test_atomic_write_does_not_leave_tmp(tmp_path):
    path = tmp_path / "cp.json"
    cp = Checkpoint(path)
    cp.save({"n": 1})
    files = list(tmp_path.iterdir())
    assert any(f.name == "cp.json" for f in files)
    assert not any(f.suffix == ".tmp" for f in files)
