# Persistent operation

## P2.1 journal-driven wake conditions

Parent 7aa7778. Fixed Windows RED e578a5f35318ac9fafcbc9410e27e9ccbdb7949b634737f292a5f51fe060a801 failed three new cases. GREEN 62db09e2fcf692a746599f33f3bb00e31537b496e604e071525d2e2d3af18e40 passed 279/279 without failures, errors or skips.

venture-operate derives a wake reason, epoch time when known and experiment ID from the existing stores. The return value confers no authority and schedules no background work. Reopen and recompute after interruption. A newly scoped single local research restoration can consume the next available cycle immediately. A blocked or unchanged scope yields for evidence. Research respects both cooldowns and the existing deadline. Long delays yield to the caller when they exceed the remaining sleep budget. Recheck reservation identity after sleep and refuse a changed checkpoint. Cancellation, expiry, irreproducible source and one-cycle restart cases were tested offline with temporary stores and controlled clocks.

No service, schema or independent scheduler was added. Roll back by reverting the loop changes and preserving all journals. Both-lane interruption, persistent inference queues and native fairness remain open.
