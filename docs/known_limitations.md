# Known limitations

Aggregated from per-scenario notes. None are software bugs; all are
properties the protocol does not (and in most cases cannot) provide
given the current design.

| Scenario | Limitation | Why | Mitigation |
|----------|-----------|-----|-----------|
| 19 blackhole_ring | An airtight ring of black holes around a victim cuts the victim off | No protocol-level path exists; every immediate neighbor refuses to relay | Mobility (mule routing — see scenario 14) or future reputation-driven path selection |
| 31 traffic_analysis | Honest-but-curious observer can map every unicast to (sender, recipient) | `sender_pk` and `recipient_pk` are cleartext by design | Wrap unicast in onion / mixnet layer (future) |
| 32 sender_anonymity | Original sender's `sender_pk` is visible at every hop | Signature verification requires the pk | Inherent — would need ring signatures to fix |
| 33 recipient_unlinkability | Multiple unicasts to the same recipient are linkable | `recipient_pk` is in cleartext for routing | Sealed-sender style obfuscation (future) |
| 10 disaster_zone_5k | Below ~3 neighbors/node, cross-partition delivery is impossible | Fundamental: no connectivity | None — store-and-forward with mules helps within partitions |
| 28 message_storm | 100 simultaneous publishes drop mean delivery below 20% | MAC contention is real | Adaptive rebroadcast probability + jittered publish |

All other 28 scenarios meet their published pass criteria.
