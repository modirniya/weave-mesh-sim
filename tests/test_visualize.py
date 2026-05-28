"""Phase 10 visualization smoke tests — each produces a non-empty file."""
from __future__ import annotations

from mesh.protocol.log import EventLog
from sim.visualize import (
    congestion_heatmap,
    delivery_time_series,
    propagation_animation,
    scatter_node_states,
    topology_graph,
)
from sim.world import Position, World


def _world() -> World:
    w = World(100, 100, range_m=25.0)
    for i in range(8):
        w.add_node(i, Position(10 + i * 10, 50))
    return w


def _log() -> EventLog:
    log = EventLog()
    mid = b"\xab" * 16
    log.record(0.0, "publish", node=0, msg_id=mid)
    for i in range(1, 8):
        log.record(0.05 * i, "receive_new", node=i, msg_id=mid, hop=i)
    return log


def test_scatter_writes_file(tmp_path):
    out = scatter_node_states(_world(), received_node_ids={1, 2, 3}, sender_id=0,
                              out_path=tmp_path / "scatter.png")
    assert out.exists() and out.stat().st_size > 0


def test_animation_writes_file(tmp_path):
    out = propagation_animation(_world(), _log(), out_path=tmp_path / "prop.gif")
    assert out.exists() and out.stat().st_size > 0


def test_heatmap_writes_file(tmp_path):
    out = congestion_heatmap(_world(), _log(), out_path=tmp_path / "heat.png")
    assert out.exists() and out.stat().st_size > 0


def test_topology_writes_file(tmp_path):
    out = topology_graph(_world(), out_path=tmp_path / "topo.png")
    assert out.exists() and out.stat().st_size > 0


def test_timeseries_writes_file(tmp_path):
    out = delivery_time_series(_log(), sim_duration_s=1.0, expected=7,
                               out_path=tmp_path / "ts.png")
    assert out.exists() and out.stat().st_size > 0
