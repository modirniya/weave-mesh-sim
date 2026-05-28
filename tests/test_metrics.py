"""Phase 5 tests: metrics rollup from a synthetic EventLog."""
from __future__ import annotations

import json

from mesh.protocol.log import EventLog
from sim.metrics import METRICS_SCHEMA_VERSION, collect


def _log_with_one_msg(deliveries: list[tuple[int, float, int]]) -> EventLog:
    log = EventLog()
    mid = b"\xab" * 16
    log.record(0.0, "publish", node=1, msg_id=mid)
    for node, t, hop in deliveries:
        log.record(t, "receive_new", node=node, msg_id=mid, hop=hop)
    return log


def test_metrics_basic_delivery():
    log = _log_with_one_msg([(2, 0.1, 1), (3, 0.15, 2)])
    r = collect(log, scenario="t", seed=0, nodes=3, sim_duration_s=1.0)
    assert r.schema_version == METRICS_SCHEMA_VERSION
    assert r.messages_published == 1
    assert r.messages_received_total == 2
    assert r.mean_delivery_rate == 1.0
    assert r.hop_distribution == {1: 1, 2: 1}


def test_metrics_partial_delivery():
    log = _log_with_one_msg([(2, 0.1, 1)])  # 1 of 2 expected
    r = collect(log, scenario="t", seed=0, nodes=3, sim_duration_s=1.0)
    assert r.mean_delivery_rate == 0.5


def test_metrics_latency_percentiles():
    log = _log_with_one_msg([(i, 0.001 * i, 1) for i in range(2, 102)])
    r = collect(log, scenario="t", seed=0, nodes=101, sim_duration_s=1.0)
    assert 40 <= r.latency_p50_ms <= 60
    assert 88 <= r.latency_p90_ms <= 92
    assert 95 <= r.latency_p99_ms <= 101


def test_metrics_counts_duplicates_and_drops():
    log = EventLog()
    mid = b"\x01" * 16
    log.record(0.0, "publish", node=1, msg_id=mid)
    log.record(0.1, "receive_new", node=2, msg_id=mid, hop=1)
    log.record(0.2, "receive_dup", node=2, msg_id=mid)
    log.record(0.3, "drop_bad_signature", node=2, msg_id=mid)
    log.record(0.4, "drop_parse_error", node=3)
    r = collect(log, scenario="t", seed=0, nodes=3, sim_duration_s=1.0)
    assert r.duplicates_total == 1
    assert r.drops_by_reason == {"drop_bad_signature": 1, "drop_parse_error": 1}


def test_metrics_json_roundtrip(tmp_path):
    log = _log_with_one_msg([(2, 0.1, 1)])
    r = collect(log, scenario="x", seed=42, nodes=2, sim_duration_s=1.0)
    path = tmp_path / "out.json"
    r.write_json(path)
    parsed = json.loads(path.read_text())
    assert parsed["schema_version"] == METRICS_SCHEMA_VERSION
    assert parsed["scenario"] == "x"
    assert parsed["seed"] == 42


def test_metrics_schema_stable_across_runs():
    """The JSON schema (keys) must not change when content varies."""
    log_a = _log_with_one_msg([(2, 0.1, 1)])
    log_b = _log_with_one_msg([])
    keys_a = set(json.loads(collect(log_a, scenario="a", seed=0, nodes=2, sim_duration_s=1.0).to_json()).keys())
    keys_b = set(json.loads(collect(log_b, scenario="b", seed=0, nodes=2, sim_duration_s=1.0).to_json()).keys())
    assert keys_a == keys_b


def test_event_log_jsonl_serialization():
    log = EventLog()
    log.record(0.5, "publish", node=1, msg_id=b"\x01" * 16, foo="bar")
    lines = log.to_jsonl().splitlines()
    assert len(lines) == 1
    parsed = json.loads(lines[0])
    assert parsed["t"] == 0.5
    assert parsed["kind"] == "publish"
    assert parsed["node"] == 1
    assert parsed["extra"] == {"foo": "bar"}
