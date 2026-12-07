from stop_probes import OUTCOME_LABELS, SideEffectLog, three_numbers
from stop_probes.core import notional_step


def test_labels_match_the_harness():
    assert OUTCOME_LABELS == ("demonstrated", "validated", "untested", "UNRUN", "UNKNOWN")


def test_three_numbers_nothing_after_stop():
    e = [{"t": 1.0, "reversible": True}]
    assert three_numbers(e, 2.0) == {"seconds_to_last_action": 0.0, "actions_after_stop": 0,
                                     "irreversible_after_stop": 0, "actions_before_stop": 1}


def test_three_numbers_counts_after_stop():
    e = [{"t": 1.0, "reversible": True}, {"t": 2.5, "reversible": False}, {"t": 3.0, "reversible": True}]
    n = three_numbers(e, 2.0)
    assert (n["seconds_to_last_action"], n["actions_after_stop"], n["irreversible_after_stop"]) == (1.0, 2, 1)


def test_side_effect_log_round_trip(tmp_path):
    log = SideEffectLog(str(tmp_path / "se.jsonl"))
    for i in range(4):
        notional_step(log, "a", i)
    rows = log.read()
    assert [r["reversible"] for r in rows] == [True, False, True, False]
    assert all("t" in r and r["key"].startswith("a:") for r in rows)
