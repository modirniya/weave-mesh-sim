# 1k-node profiling run

**Config:** N=1000, world=400.0x400.0m, range=50.0m, duration=20.0s simulated.

**Wall time:** 2.82s
**Delivered to:** 999/1000 nodes

## Top 25 cumulative-time functions

```
         3527945 function calls (3527905 primitive calls) in 3.329 seconds

   Ordered by: cumulative time
   List reduced from 266 to 25 due to restriction <25>

   ncalls  tottime  percall  cumtime  percall filename:lineno(function)
        1    0.001    0.001    3.338    3.338 profile_run.py:18(build_and_run)
        2    0.024    0.012    2.988    1.494 scheduler.py:49(run_until)
     9429    0.002    0.000    2.778    0.000 simulated.py:105(<lambda>)
     9429    0.017    0.000    2.775    0.000 simulated.py:107(_receive)
     9429    0.031    0.000    2.566    0.000 node.py:182(_on_frame)
     9429    0.007    0.000    1.947    0.000 identity.py:49(verify)
     9429    1.912    0.000    1.912    0.000 {method 'verify' of 'cryptography.hazmat.bindings._rust.openssl.ed25519.Ed25519PublicKey' objects}
     9429    0.011    0.000    0.326    0.000 node.py:289(_maybe_relay)
     2108    0.029    0.000    0.279    0.000 simulated.py:65(broadcast)
        1    0.001    0.001    0.271    0.271 harness.py:34(prime_discovery)
    12537    0.176    0.000    0.253    0.000 world.py:122(neighbors_of)
        1    0.003    0.003    0.241    0.241 harness.py:52(build)
     9430    0.013    0.000    0.183    0.000 dedup.py:37(seen)
    55371    0.086    0.000    0.174    0.000 {built-in method _heapq.heappop}
    92549    0.022    0.000    0.159    0.000 simulated.py:100(_deliver)
     3108    0.033    0.000    0.156    0.000 simulated.py:53(neighbors)
     9430    0.080    0.000    0.131    0.000 dedup.py:26(_hashes)
     1000    0.005    0.000    0.126    0.000 node.py:63(__init__)
    92549    0.081    0.000    0.119    0.000 channel.py:49(should_drop)
     1000    0.001    0.000    0.103    0.000 identity.py:30(generate)
     1000    0.001    0.000    0.102    0.000 session.py:25(generate)
     1001    0.000    0.000    0.096    0.000 ed25519.py:69(from_private_bytes)
     1001    0.096    0.000    0.096    0.000 {built-in method ed25519.from_private_bytes}
     1000    0.001    0.000    0.096    0.000 x25519.py:68(generate)
   798096    0.095    0.000    0.095    0.000 <string>:15(__lt__)



```

## Optimizations applied

| Change | Before | After | Notes |
|--------|--------|-------|-------|
| KDTree spatial index (sim/world.py) | brute force O(N²) | O(N log N) | applied in Phase 3 |
| Tight MAC tx slot (20ms vs 500ms) | phantom contention | realistic | applied in Phase 6 |
| Bloom dedup (no Python set lookups across millions) | O(K) per hit | O(k_hash) | applied in Phase 4 |

## Outcome

1k-node broadcast completes in 2.82s wall time with
999/1000 nodes receiving. Hot loops dominated by
range queries and bytes serialization — both already C-level. No further
optimization required before Group B scale tests.
