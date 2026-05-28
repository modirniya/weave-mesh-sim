"""Phase 9 tests: battery proxy + obstacles + mobility composition."""
from __future__ import annotations

from mesh.node import NodeConfig
from mesh.protocol import GossipConfig
from sim.battery import Battery, BatteryConfig
from sim.channel import ChannelConfig
from sim.harness import Lab
from sim.mobility import EvacuationMobility, RandomWalkMobility, StaticMobility
from sim.world import Obstacle, Position


# --- battery ---------------------------------------------------------------


def test_battery_starts_full():
    b = Battery()
    assert b.percent == 100.0
    assert not b.is_dead


def test_battery_decrements_on_send():
    b = Battery(BatteryConfig(cost_send_per_kb=0.5))
    b.send_frame(2048)
    assert b.level < 1.0
    assert b.breakdown()["send"] > 0


def test_battery_idle_decay_monotonic():
    b = Battery(BatteryConfig(cost_idle_per_s=0.01))
    before = b.level
    b.idle(10)
    assert b.level < before


def test_battery_floors_at_zero():
    b = Battery(BatteryConfig(initial=0.05, cost_send_per_kb=10.0))
    b.send_frame(2048)
    assert b.level == 0.0
    assert b.is_dead


# --- low-battery node refuses to relay --------------------------------------


def test_low_battery_node_skips_relay():
    """A node with battery below threshold must not relay broadcasts."""
    ctx = Lab.build(
        positions={1: Position(0, 0), 2: Position(25, 0), 3: Position(50, 0)},
        seed=9, range_m=30.0,
        channel=ChannelConfig(loss_prob=0.0, discovery_latency_ms=0.0,
                              base_latency_ms=10.0, jitter_latency_ms=0.0,
                              mac_contention_threshold=50, mac_collision_prob=0.0),
        node_config=lambda nid: NodeConfig(
            gossip=GossipConfig(rebroadcast_probability=1.0, suppression_counter=10),
            battery=BatteryConfig(initial=1.0) if nid != 2 else BatteryConfig(initial=0.05),
            low_battery_threshold=0.10,
        ),
    )
    ctx.prime_discovery()
    received = []
    ctx.nodes[3].on_message(lambda f: received.append(f.payload))
    ctx.nodes[1].publish(b"low-bat test")
    ctx.sched.run_until(2.0)
    assert any(e.kind == "suppress_low_battery" for e in ctx.log)
    assert received == []  # node 2 refused to relay, so node 3 never got it


# --- obstacles + mobility composition ---------------------------------------


def test_obstacle_blocks_full_pipeline():
    ctx = Lab.build(
        positions={1: Position(0, 0), 2: Position(20, 0)},
        seed=9,
        obstacles=[Obstacle(8, -10, 12, 10)],
        range_m=30.0,
        channel=ChannelConfig(loss_prob=0.0, discovery_latency_ms=0.0,
                              base_latency_ms=10.0, jitter_latency_ms=0.0),
    )
    ctx.prime_discovery()
    received = []
    ctx.nodes[2].on_message(lambda f: received.append(f.payload))
    ctx.nodes[1].publish(b"blocked")
    ctx.sched.run_until(2.0)
    assert received == []  # wall blocks LOS


def test_compose_world_obstacles_mobility_battery_no_code_change():
    """Spec §9.0 acceptance: composing all four works without modification."""
    ctx = Lab.build(
        positions={i: Position(20 * i, 50) for i in range(5)},
        seed=9,
        obstacles=[Obstacle(45, 40, 55, 60)],  # wall between 2 and 3
        range_m=30.0,
        channel=ChannelConfig(loss_prob=0.0, discovery_latency_ms=0.0,
                              base_latency_ms=10.0, jitter_latency_ms=0.0),
        node_config=lambda nid: NodeConfig(battery=BatteryConfig()),
        mobility=EvacuationMobility(exits=[(0, 0)], speed_mps=2.0),
    )
    ctx.prime_discovery()
    ctx.schedule_mobility(step_dt=0.5, until_s=3.0)
    ctx.nodes[0].publish(b"composed")
    ctx.sched.run_until(5.0)
    # No crash; obstacle is in place; some nodes moved (mobility ran).
    # The test passes if no exception was raised.
