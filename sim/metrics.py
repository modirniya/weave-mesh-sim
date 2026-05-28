"""Metrics collector (spec §8).

Operates on an EventLog produced during a scenario. Exports:
- delivery_rate per message_id (fraction of intended recipients)
- delivery_latency p50/p90/p99
- hop distribution
- duplicate_rate per node per message
- bytes per node per minute (requires events including byte counts)
- battery proxy (when present)
- partition events (count + total duration)
- adversarial impact (delta when bad actors are present)
- MAC contention rate (from channel stats, passed separately)
- crypto cost (sum of sig-verify timings if measured)
"""
from __future__ import annotations

import json
import statistics
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.table import Table

from mesh.protocol.event_schema import EVENT_SCHEMA_VERSION
from mesh.protocol.log import EventLog

METRICS_SCHEMA_VERSION = "1.0.0"


@dataclass
class PartitionEvent:
    start_t: float
    end_t: float | None
    components: int


@dataclass
class MetricsReport:
    schema_version: str = METRICS_SCHEMA_VERSION
    event_schema_version: str = EVENT_SCHEMA_VERSION
    scenario: str = ""
    seed: int = 0
    sim_duration_s: float = 0.0
    nodes: int = 0
    messages_published: int = 0
    messages_received_total: int = 0
    duplicates_total: int = 0
    delivery_rate: dict[str, float] = field(default_factory=dict)  # mid_hex -> fraction
    mean_delivery_rate: float = 0.0
    latency_p50_ms: float = 0.0
    latency_p90_ms: float = 0.0
    latency_p99_ms: float = 0.0
    hop_distribution: dict[int, int] = field(default_factory=dict)
    bytes_sent_total: int = 0
    bandwidth_per_node_per_min: float = 0.0
    drops_by_reason: dict[str, int] = field(default_factory=dict)
    partitions: list[PartitionEvent] = field(default_factory=list)
    mac_contention_rate: float = 0.0
    sig_verify_count: int = 0
    # Publisher fairness (spec §28 / Path A Phase 8): when there are multiple
    # publishers, are delivery rates uniform across them or concentrated in
    # a few "winners"? Gini coefficient over per-msg DR (0 = perfectly
    # uniform, 1 = one msg wins everything).
    delivery_rate_gini: float = 0.0
    fraction_publishers_with_dr_above_half: float = 0.0
    extra: dict[str, Any] = field(default_factory=dict)

    def to_json(self) -> str:
        d = asdict(self)
        # convert int keys (hop_distribution) to str for JSON
        d["hop_distribution"] = {str(k): v for k, v in self.hop_distribution.items()}
        return json.dumps(d, indent=2, sort_keys=True)

    def write_json(self, path: Path | str) -> None:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(self.to_json())

    def pretty(self, console: Console | None = None) -> None:
        c = console or Console()
        t = Table(title=f"Scenario: {self.scenario}  (seed={self.seed})")
        t.add_column("metric")
        t.add_column("value")
        t.add_row("nodes", str(self.nodes))
        t.add_row("sim duration (s)", f"{self.sim_duration_s:.2f}")
        t.add_row("messages published", str(self.messages_published))
        t.add_row("messages received (total)", str(self.messages_received_total))
        t.add_row("duplicate receives", str(self.duplicates_total))
        t.add_row("mean delivery rate", f"{self.mean_delivery_rate:.3f}")
        t.add_row("latency p50/p90/p99 (ms)",
                  f"{self.latency_p50_ms:.1f} / {self.latency_p90_ms:.1f} / {self.latency_p99_ms:.1f}")
        t.add_row("bytes sent (total)", str(self.bytes_sent_total))
        t.add_row("bw per node per min", f"{self.bandwidth_per_node_per_min:.1f}")
        t.add_row("MAC contention rate", f"{self.mac_contention_rate:.3f}")
        t.add_row("partitions", str(len(self.partitions)))
        if self.drops_by_reason:
            t.add_row("drops", ", ".join(f"{k}={v}" for k, v in self.drops_by_reason.items()))
        c.print(t)


def _gini(values: list[float]) -> float:
    """Gini coefficient over a list of non-negative values.

    0 = perfect equality (all the same), 1 = max inequality (one item gets it all).
    """
    if not values:
        return 0.0
    s = sorted(values)
    n = len(s)
    total = sum(s)
    if total == 0:
        return 0.0
    cumulative = 0.0
    for i, v in enumerate(s, start=1):
        cumulative += i * v
    return (2 * cumulative) / (n * total) - (n + 1) / n


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    values = sorted(values)
    k = (len(values) - 1) * pct
    f = int(k)
    c = min(f + 1, len(values) - 1)
    if f == c:
        return values[f]
    return values[f] + (values[c] - values[f]) * (k - f)


def collect(
    log: EventLog,
    *,
    scenario: str,
    seed: int,
    nodes: int,
    sim_duration_s: float,
    expected_recipients_per_msg: int | None = None,
    bytes_per_frame: int = 0,
    mac_contention_rate: float = 0.0,
    extra: dict[str, Any] | None = None,
) -> MetricsReport:
    """Roll up an EventLog into a MetricsReport."""
    publishes: dict[str, float] = {}  # msg_id -> publish_time
    receives: dict[str, list[tuple[int, float, int]]] = {}  # mid -> [(node, t, hop)]
    duplicates_total = 0
    drops: dict[str, int] = {}
    sig_verify_count = 0

    for e in log:
        if e.kind == "publish" and e.msg_id:
            publishes.setdefault(e.msg_id, e.t)
        elif e.kind == "receive_new" and e.msg_id:
            receives.setdefault(e.msg_id, []).append((e.node or 0, e.t, e.extra.get("hop", 0)))
        elif e.kind == "receive_dup":
            duplicates_total += 1
        elif e.kind.startswith("drop_"):
            drops[e.kind] = drops.get(e.kind, 0) + 1
        elif e.kind == "verify_sig":
            sig_verify_count += 1

    delivery_rate: dict[str, float] = {}
    latencies_ms: list[float] = []
    hop_dist: dict[int, int] = {}
    total_recv = 0

    for mid, pub_t in publishes.items():
        recvs = receives.get(mid, [])
        total_recv += len(recvs)
        if expected_recipients_per_msg is not None and expected_recipients_per_msg > 0:
            dr = len(recvs) / expected_recipients_per_msg
        elif nodes > 1:
            dr = len(recvs) / (nodes - 1)
        else:
            dr = 0.0
        delivery_rate[mid] = min(dr, 1.0)
        for _, t, hop in recvs:
            latencies_ms.append((t - pub_t) * 1000.0)
            hop_dist[hop] = hop_dist.get(hop, 0) + 1

    mean_dr = statistics.fmean(delivery_rate.values()) if delivery_rate else 0.0
    dr_values = list(delivery_rate.values())
    dr_gini = _gini(dr_values)
    fraction_above_half = (
        sum(1 for v in dr_values if v > 0.5) / len(dr_values) if dr_values else 0.0
    )
    bytes_sent = bytes_per_frame * sum(1 for e in log if e.kind in ("publish", "relay"))
    bw = (bytes_sent / max(nodes, 1)) / max(sim_duration_s / 60.0, 1e-9)

    return MetricsReport(
        scenario=scenario,
        seed=seed,
        sim_duration_s=sim_duration_s,
        nodes=nodes,
        messages_published=len(publishes),
        messages_received_total=total_recv,
        duplicates_total=duplicates_total,
        delivery_rate=delivery_rate,
        mean_delivery_rate=mean_dr,
        latency_p50_ms=_percentile(latencies_ms, 0.5),
        latency_p90_ms=_percentile(latencies_ms, 0.9),
        latency_p99_ms=_percentile(latencies_ms, 0.99),
        hop_distribution=hop_dist,
        bytes_sent_total=bytes_sent,
        bandwidth_per_node_per_min=bw,
        drops_by_reason=drops,
        partitions=[],  # populated by scenario when it tracks topology
        mac_contention_rate=mac_contention_rate,
        sig_verify_count=sig_verify_count,
        delivery_rate_gini=dr_gini,
        fraction_publishers_with_dr_above_half=fraction_above_half,
        extra=extra or {},
    )
