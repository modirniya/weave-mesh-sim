"""Visualization (spec §9). All functions write to disk; matplotlib only.

Optional — controlled by scenario `--visualize` flag; importing this module
does not import GUI backends.
"""
from __future__ import annotations

from pathlib import Path
from typing import Iterable

import matplotlib

matplotlib.use("Agg")  # headless
import matplotlib.pyplot as plt
import networkx as nx
import numpy as np

from mesh.protocol.log import EventLog
from sim.world import World


def scatter_node_states(
    world: World,
    received_node_ids: Iterable[int],
    *,
    sender_id: int | None = None,
    title: str = "Node states",
    out_path: Path | str,
) -> Path:
    """2D scatter of all nodes, coloured by whether they received the message."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    recv = set(received_node_ids)
    xs, ys, colors = [], [], []
    for nid in world.all_node_ids():
        p = world.position(nid)
        xs.append(p.x)
        ys.append(p.y)
        if nid == sender_id:
            colors.append("red")
        elif nid in recv:
            colors.append("green")
        else:
            colors.append("lightgray")
    fig, ax = plt.subplots(figsize=(8, 6))
    ax.scatter(xs, ys, c=colors, s=20)
    ax.set_xlim(0, world.width)
    ax.set_ylim(0, world.height)
    ax.set_aspect("equal")
    ax.set_title(title)
    fig.savefig(out_path, dpi=100, bbox_inches="tight")
    plt.close(fig)
    return out_path


def propagation_animation(
    world: World,
    log: EventLog,
    *,
    out_path: Path | str,
    frames: int = 30,
) -> Path:
    """Stitch together scatter snapshots of message propagation."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    receives = [e for e in log if e.kind == "receive_new"]
    if not receives:
        # write an empty placeholder so the test can find an output file
        fig, ax = plt.subplots()
        ax.set_title("no propagation events")
        fig.savefig(out_path, dpi=80)
        plt.close(fig)
        return out_path
    times = sorted({e.t for e in receives})
    # subsample to `frames` snapshots
    if len(times) > frames:
        step = len(times) // frames
        times = times[::step]
    from matplotlib.animation import FuncAnimation

    fig, ax = plt.subplots(figsize=(8, 6))
    ax.set_xlim(0, world.width)
    ax.set_ylim(0, world.height)
    ax.set_aspect("equal")

    def render(t):
        ax.clear()
        ax.set_xlim(0, world.width)
        ax.set_ylim(0, world.height)
        ax.set_aspect("equal")
        ax.set_title(f"t={t:.2f}s")
        received = {e.node for e in receives if e.t <= t and e.node is not None}
        for nid in world.all_node_ids():
            p = world.position(nid)
            color = "green" if nid in received else "lightgray"
            ax.scatter([p.x], [p.y], c=color, s=20)

    anim = FuncAnimation(fig, render, frames=times, interval=200)
    # GIF — pillow writer is built-in
    anim.save(str(out_path), writer="pillow", fps=4)
    plt.close(fig)
    return out_path


def congestion_heatmap(world: World, log: EventLog, *, out_path: Path | str, bins: int = 40) -> Path:
    """Spatial density of receive events as a heatmap."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    xs, ys = [], []
    for e in log.of_kind("receive_new"):
        if e.node is not None and e.node in world.all_node_ids():
            p = world.position(e.node)
            xs.append(p.x)
            ys.append(p.y)
    fig, ax = plt.subplots(figsize=(8, 6))
    if xs:
        ax.hist2d(xs, ys, bins=bins, range=[[0, world.width], [0, world.height]], cmap="hot")
    ax.set_xlim(0, world.width)
    ax.set_ylim(0, world.height)
    ax.set_aspect("equal")
    ax.set_title("congestion heatmap (receive events)")
    fig.savefig(out_path, dpi=100, bbox_inches="tight")
    plt.close(fig)
    return out_path


def topology_graph(world: World, *, out_path: Path | str, range_m: float | None = None) -> Path:
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    g = nx.Graph()
    for nid in world.all_node_ids():
        p = world.position(nid)
        g.add_node(nid, pos=(p.x, p.y))
    for nid in world.all_node_ids():
        for other in world.neighbors_of(nid, max_range=range_m):
            if other > nid:
                g.add_edge(nid, other)
    fig, ax = plt.subplots(figsize=(8, 6))
    pos = nx.get_node_attributes(g, "pos")
    nx.draw_networkx_edges(g, pos, ax=ax, alpha=0.3, width=0.5)
    nx.draw_networkx_nodes(g, pos, ax=ax, node_size=20)
    ax.set_title("topology (current neighbors)")
    fig.savefig(out_path, dpi=100, bbox_inches="tight")
    plt.close(fig)
    return out_path


def delivery_time_series(log: EventLog, *, sim_duration_s: float, expected: int, out_path: Path | str) -> Path:
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    times = sorted(e.t for e in log.of_kind("receive_new"))
    cumulative = np.arange(1, len(times) + 1, dtype=float) / max(expected, 1)
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.plot(times, cumulative)
    ax.set_xlim(0, sim_duration_s)
    ax.set_ylim(0, 1.05)
    ax.set_xlabel("simulated time (s)")
    ax.set_ylabel("fraction delivered")
    ax.set_title("delivery time series")
    ax.grid(True, alpha=0.3)
    fig.savefig(out_path, dpi=100, bbox_inches="tight")
    plt.close(fig)
    return out_path
