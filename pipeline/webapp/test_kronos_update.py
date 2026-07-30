from kronos_update import parse_ahead_behind, parse_dirty_tracked


def test_parse_dirty_tracked_ignores_untracked():
    porcelain = " M finetune_csv/finetune_base_model.py\n?? finetune_csv/configs/config_ibm.yaml\n"
    assert parse_dirty_tracked(porcelain) == ["finetune_csv/finetune_base_model.py"]


def test_parse_dirty_tracked_handles_multiple_statuses():
    porcelain = "M  a.py\n D b.py\nA  c.py\n?? d.txt\n"
    assert parse_dirty_tracked(porcelain) == ["a.py", "b.py", "c.py"]


def test_parse_dirty_tracked_empty():
    assert parse_dirty_tracked("") == []


def test_parse_ahead_behind_basic():
    assert parse_ahead_behind("2\t5\n") == (2, 5)


def test_parse_ahead_behind_zero_zero():
    assert parse_ahead_behind("0\t0\n") == (0, 0)


def test_parse_ahead_behind_malformed_defaults_zero():
    assert parse_ahead_behind("") == (0, 0)
    assert parse_ahead_behind("garbage") == (0, 0)
