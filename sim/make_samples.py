"""Generate sample visualisations for the 5+ representative scenarios."""
from __future__ import annotations

from pathlib import Path

from sim.scenarios import (
    s01_two_nodes_in_range,
    s02_linear_chain,
    s03_star_topology,
    s07_stadium_60k_static,
    s12_evacuation,
    s20_eclipse,
)
from sim.visualize import (
    congestion_heatmap,
    delivery_time_series,
    scatter_node_states,
    topology_graph,
)


def main():
    out = Path("visualizations/samples")
    out.mkdir(parents=True, exist_ok=True)

    # 1) two_nodes
    from sim.harness import Lab
    from sim.world import Position
    ctx = Lab.build(positions={1: Position(0, 0), 2: Position(20, 0)}, seed=1, range_m=50.0)
    ctx.prime_discovery()
    ctx.nodes[1].publish(b"hi")
    ctx.sched.run_until(1.0)
    scatter_node_states(ctx.world, received_node_ids={2}, sender_id=1,
                        title="01 two_nodes_in_range", out_path=out / "01_scatter.png")
    topology_graph(ctx.world, out_path=out / "01_topology.png")

    # 2) linear chain
    s02_linear_chain.run()
    ctx2 = Lab.build(positions={i: Position(i * 25.0, 50.0) for i in range(10)},
                    seed=2, world_w=300, world_h=100, range_m=30.0)
    ctx2.prime_discovery()
    topology_graph(ctx2.world, out_path=out / "02_linear_chain_topology.png")

    # 3) star topology
    import math
    cx, cy = 100.0, 100.0
    positions = {0: Position(cx, cy)}
    for i in range(20):
        ang = 2 * math.pi * i / 20
        positions[i + 1] = Position(cx + 30 * math.cos(ang), cy + 30 * math.sin(ang))
    ctx3 = Lab.build(positions=positions, seed=3, range_m=40.0)
    ctx3.prime_discovery()
    topology_graph(ctx3.world, out_path=out / "03_star_topology.png")

    # 4) stadium scale (use the actual run output)
    ctx4 = Lab.build(positions={i: Position((i % 80) * 2.5, (i // 80) * 3.0) for i in range(800)},
                    seed=7, world_w=200, world_h=150, range_m=15.0)
    ctx4.prime_discovery(run_until_s=1.0)
    ctx4.nodes[0].publish(b"goal")
    ctx4.sched.run_until(20.0)
    delivered = {e.node for e in ctx4.log if e.kind == "receive_new"}
    scatter_node_states(ctx4.world, received_node_ids=delivered, sender_id=0,
                        title="07 stadium broadcast", out_path=out / "07_stadium_scatter.png")
    congestion_heatmap(ctx4.world, ctx4.log, out_path=out / "07_stadium_heatmap.png")
    delivery_time_series(ctx4.log, sim_duration_s=20.0, expected=800,
                         out_path=out / "07_stadium_timeseries.png")

    # 5) evacuation
    er = s12_evacuation.run()
    # er.metrics has the data but we need positions. Easier to just generate fresh.
    from sim.mobility import EvacuationMobility
    ctx5 = Lab.build(positions={i: Position(50 + (i % 20) * 15, 50 + (i // 20) * 15) for i in range(200)},
                    seed=12, world_w=400, world_h=400, range_m=30.0,
                    mobility=EvacuationMobility(exits=[(0,0),(400,0),(0,400),(400,400)], speed_mps=1.5))
    ctx5.prime_discovery(run_until_s=1.0)
    ctx5.schedule_mobility(step_dt=1.0, until_s=20.0)
    ctx5.sched.run_until(20.0)
    topology_graph(ctx5.world, out_path=out / "12_evacuation_topology.png")
    scatter_node_states(ctx5.world, received_node_ids=set(), title="12 evacuation",
                        out_path=out / "12_evacuation_scatter.png")

    print(f"Wrote samples to {out}/")


if __name__ == "__main__":
    main()
