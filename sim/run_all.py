"""Run all 34 scenarios end-to-end and write a results bundle.

Used by `make all-scenarios` to produce results/ JSON files for every
scenario and a top-level summary.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

from sim.scenarios import (
    s01_two_nodes_in_range, s02_linear_chain, s03_star_topology,
    s04_disconnected_partitions, s05_single_node_broadcast, s06_crypto_roundtrip,
    s07_stadium_60k_static, s08_festival_20k_random_walk, s09_urban_protest,
    s10_disaster_zone, s11_halftime_flow, s12_evacuation, s13_arrival_wave,
    s14_bridging_node, s15_partition_recovery, s16_sybil_1pct, s17_sybil_20pct,
    s18_spammer_flood, s19_blackhole_ring, s20_eclipse, s21_replay, s22_forgery,
    s23_bandwidth_flood, s24_mixed_adversary, s25_low_battery, s26_high_churn,
    s27_clock_skew, s28_message_storm, s29_large_payload, s30_cold_start,
    s31_traffic_analysis, s32_sender_anonymity, s33_recipient_unlinkability,
    s34_forward_secrecy,
)

SCENARIOS = [
    s01_two_nodes_in_range, s02_linear_chain, s03_star_topology,
    s04_disconnected_partitions, s05_single_node_broadcast, s06_crypto_roundtrip,
    s07_stadium_60k_static, s08_festival_20k_random_walk, s09_urban_protest,
    s10_disaster_zone, s11_halftime_flow, s12_evacuation, s13_arrival_wave,
    s14_bridging_node, s15_partition_recovery, s16_sybil_1pct, s17_sybil_20pct,
    s18_spammer_flood, s19_blackhole_ring, s20_eclipse, s21_replay, s22_forgery,
    s23_bandwidth_flood, s24_mixed_adversary, s25_low_battery, s26_high_churn,
    s27_clock_skew, s28_message_storm, s29_large_payload, s30_cold_start,
    s31_traffic_analysis, s32_sender_anonymity, s33_recipient_unlinkability,
    s34_forward_secrecy,
]


def main() -> int:
    out_dir = Path("results")
    out_dir.mkdir(parents=True, exist_ok=True)
    summary = []
    failures = 0
    t0 = time.perf_counter()
    for mod in SCENARIOS:
        start = time.perf_counter()
        try:
            result = mod.run()
            ok = mod.pass_criteria(result)
            result.metrics.write_json(out_dir / f"{mod.NAME}.json")
            elapsed = time.perf_counter() - start
            summary.append({"scenario": mod.NAME, "pass": ok, "elapsed_s": elapsed})
            print(f"{'PASS' if ok else 'FAIL'}  {mod.NAME:40s}  {elapsed:6.2f}s")
            if not ok:
                failures += 1
        except Exception as e:
            elapsed = time.perf_counter() - start
            summary.append({"scenario": mod.NAME, "pass": False,
                            "elapsed_s": elapsed, "error": str(e)})
            print(f"ERR   {mod.NAME:40s}  {elapsed:6.2f}s  {e}")
            failures += 1
    total = time.perf_counter() - t0
    (out_dir / "_summary.json").write_text(json.dumps(
        {"total_elapsed_s": total, "failures": failures, "scenarios": summary},
        indent=2,
    ))
    print(f"\n{len(SCENARIOS) - failures}/{len(SCENARIOS)} passing in {total:.1f}s")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
