"""Bad actor models (spec §6.4)."""
from .bandwidth_flooder import BandwidthFlooderNode
from .blackhole import BlackHoleNode
from .eclipse import EclipseAttackerNode
from .forgery import ForgeryAttackerNode
from .grayhole import GrayHoleNode
from .observer import HonestButCuriousNode
from .replay import ReplayAttackerNode
from .spammer import SpammerNode
from .sybil import SybilAttacker

__all__ = [
    "BandwidthFlooderNode",
    "BlackHoleNode",
    "EclipseAttackerNode",
    "ForgeryAttackerNode",
    "GrayHoleNode",
    "HonestButCuriousNode",
    "ReplayAttackerNode",
    "SpammerNode",
    "SybilAttacker",
]
