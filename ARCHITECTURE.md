# Architecture

The 60-second orientation for the human or AI who arrives in 3 months
and needs to be productive within an hour.

## Five layers, strict dependency direction

```
┌──────────────────────────────────────────────────────┐
│  Scenarios            (sim/scenarios/sNN_*.py)       │  ← orchestrates
├──────────────────────────────────────────────────────┤
│  Harness + Simulator  (sim/harness.py, world,        │  ← physics + topology
│                        channel, scheduler, mobility) │
├──────────────────────────────────────────────────────┤
│  Transport interface  (mesh/transport/base.py)       │  ← the seam
├──────────────────────────────────────────────────────┤
│  Protocol core        (mesh/protocol/, mesh/node.py) │  ← gossip, crypto, routing
├──────────────────────────────────────────────────────┤
│  Crypto primitives    (mesh/crypto/)                 │  ← Ed25519, X25519, sealed-box
└──────────────────────────────────────────────────────┘
```

Lower layers know nothing of higher layers. Most importantly:
- `mesh/node.py` and `mesh/protocol/` are **transport-agnostic**.
  A future Kotlin port replaces the simulated transport with the real
  Wi-Fi Aware one. Nothing else in the protocol layer changes.

## Key files (in dependency order)

| File | What it does |
|------|--------------|
| `mesh/crypto/identity.py` | Ed25519 identity keypair, sign, verify |
| `mesh/crypto/session.py` | X25519 ephemeral session keypair, ECDH |
| `mesh/crypto/sealed.py` | Sealed-box: encrypt-to-pk using ephemeral X25519 + ChaCha20-Poly1305 |
| `mesh/crypto/msgid.py` | Content-addressed 16-byte message ID |
| `mesh/protocol/message.py` | Binary wire format, signed area excludes per-hop mutable fields |
| `mesh/protocol/dedup.py` | Rotating-pair Bloom filter; checks both halves before insert |
| `mesh/protocol/storage.py` | Bounded LRU + wall-clock expiry |
| `mesh/protocol/gossip.py` | Tunable rebroadcast probability + counter suppression |
| `mesh/protocol/unicast.py` | Sealed-box envelope + ack construction |
| `mesh/protocol/antiabuse.py` | Rate limit, PoW, reputation |
| `mesh/protocol/routing/` | Epidemic and Gradient routing strategies |
| `mesh/protocol/event_schema.py` | **Versioned** registry of every event kind |
| `mesh/protocol/log.py` | Structured EventLog (strict-mode validates kinds) |
| `mesh/node.py` | Assembles all the above; the state machine |
| `mesh/transport/base.py` | Abstract Transport — the seam |
| `mesh/transport/simulated.py` | In-memory implementation bound to (World, Channel, Scheduler) |
| `mesh/adversary/` | 9 attacker subclasses of Node |
| `sim/scheduler.py` | Heap discrete-event with insertion-order tie-break |
| `sim/world.py` | scipy cKDTree-indexed 2D plane |
| `sim/channel.py` | Latency, loss, density-scaled loss, MAC contention |
| `sim/mobility.py` | 6 mobility models (static through evacuation) |
| `sim/battery.py` | Per-node energy proxy |
| `sim/metrics.py` | Rolls up EventLog → MetricsReport |
| `sim/visualize.py` | Five matplotlib chart types |
| `sim/harness.py` | `Lab.build()` one-call setup of everything |
| `sim/scenarios/` | 40 scenario files, one per spec scenario + Path A additions |

## Three load-bearing invariants

1. **Transport-agnostic protocol code**. The Kotlin port will use the
   same protocol logic with a different transport. Anything in `mesh/`
   that reaches "down" into `sim/` is a layering violation. Enforced
   informally: `mesh/` modules don't import `sim/` except for the battery
   helper that the protocol intentionally consumes.

2. **Same seed → identical event sequence**. Enforced by
   `tests/test_golden_logs.py`. Breaking determinism is a regression;
   investigate before regenerating golden fixtures.

3. **No silent failures**. Every dropped message goes through the
   structured logger with a registered kind. Strict-mode EventLog
   (`tests/test_event_schema.py`) enforces that every emitted kind is in
   `CANONICAL_EVENT_KINDS`.

## The five bugs caught during v1.0 build (kinds-of-bugs to expect)

1. **MAC tx-slot held open 500ms** (`mesh/transport/simulated.py:78`) —
   was a guess; should match real Wi-Fi frame duration (~10ms). Watch
   any change to begin_tx/end_tx timing.

2. **Bloom filter rotation losing entries** (`mesh/protocol/dedup.py`) —
   after rotation, recently-added entries became invisible. Check both
   halves before insert.

3. **Frame signature covered mutable fields** (`mesh/protocol/message.py`) —
   ttl and hop_count change per hop; including them in signed bytes
   broke verify on first relay. `signing_bytes()` carefully excludes them.

4. **`open_unicast` rejecting ACK kind** (`mesh/protocol/unicast.py`) —
   the kind check was overly narrow. ACKs use the same envelope shape.

5. **Dynamic spawns missing discovery**
   (`mesh/transport/simulated.py:_neighbors`) — nodes added after
   `prime_discovery()` need a manual re-prime call before they're visible.

## ADRs (architecture decision records)

`docs/decisions/` contains one ADR per non-obvious choice. Read in order:
- **001** sealed-box over Noise
- **002** custom heap scheduler over simpy/asyncio
- **003** gossip parameter defaults
- **004** EpidemicRouter as default

## Where the data flows

Standard broadcast publish path:

```
app code → Node.publish()
       → frame.sign with identity_sk
       → store in MessageStore
       → mark in BloomDedup
       → emit("publish")
       → transport.broadcast(bytes)
            → for each neighbor:
                 channel.should_drop() — applies loss + collision model
                 if not dropped:
                   scheduler.schedule(latency, deliver(neighbor, frame))
                        → at delivery time, recipient's transport._receive()
                             → recipient.Node._on_frame()
                                  → parse + verify
                                  → check dedup
                                  → emit("receive_new")
                                  → dispatch to app handler
                                  → _maybe_relay() → rebroadcast cascade
```

## Tags and what they mean

- `v1.0-reference` — the spec-complete implementation (34 scenarios,
  153 tests). The artifact `docs/findings.md` (v1.0) was produced from.
- `v1.0.1-prekotlin` — minimum bar for starting Android implementation.
  Sybil cliff and battery endurance characterized; the Kotlin port has
  the constraints it needs.
- `v1.1-hardened` — Path A complete. 12 additional gates added, full
  service contract in `docs/findings.md`.

## What's NOT in the codebase

By spec design and verified absent:
- Any Android / Kotlin / mobile code
- Any UI beyond matplotlib + Rich CLI tables
- Any real Wi-Fi Aware API calls
- Any backend / server / cloud / REST / push code
- Any business logic specific to a venue or event brand

The `Transport` interface in `mesh/transport/base.py` is the only seam
where real-hardware code would slot in.
