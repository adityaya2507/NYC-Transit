# CX-36 · Station catalog revalidation

**Review required.** Django CommonMiddleware adds Content-Length zero to an
empty 304. [RFC 9110 §8.6](https://www.rfc-editor.org/rfc/rfc9110#section-8.6)
only permits the length of the corresponding 200, which can vary with gzip
padding. At 882973a only the catalog 304 uses a ResponseHeaders subclass
that drops Content-Length assignments. Django still controls the conditional
decision and all other headers. Ordinary 200 and 412 responses are unchanged.
No shared middleware or settings changed. Review this framework dependency
on Django upgrades and verify headers again behind the serving proxy.

## Scope

Only GET /api/stations/ uses the validator. The bundled public catalog
does not depend on sign-in, language, live feeds or query parameters.
Its snapshot owns the serialized bytes and a weak SHA-256 ETag of those
bytes. Matching weak and strong If-None-Match values can reuse the same
representation across gzip and identity. Vary includes Accept-Encoding
on the original and revalidated responses. Cache-Control no-cache requires
HTTP caches to revalidate before reuse. The separate service-worker
offline copy and its freshness labels are unchanged.

The handler captures the snapshot once. An import clears the snapshot,
including its validator. An import of equal bytes preserves the tag.
Changed bytes require a new 200. A request already holding the previous
snapshot may finish with that revision. As before, other processes must
reload their own snapshots when replacing the underlying catalog.
The first response per revision hashes the serialized bytes under the existing
snapshot lock. The body and weak tag are published as one tuple. This holds
the lock through one digest, so an import may wait for it. Warm reads do
not acquire the lock.

## Concurrent validator construction

At 396de5a, compare e209b28 and the changed view on Python 3.12. Clear
the snapshot and parse the catalog before each batch. Release eight threads
together at a barrier to call the view directly. Count SHA-256 calls with a
wrapper delegating to the real digest. Alternate version order over 21 pairs.

| Per version | Prior draft | Shared validator |
| --- | ---: | ---: |
| Digest calls across 168 requests | 49 | 21 |
| Median calls per batch | 2 | 1 |
| Median batch process CPU, ms | 2.213 | 2.019 |

All bodies (117,244 bytes) and tags matched. Scheduling affects the previous
count and CPU timings. Only the one-digest invariant gates the regression.
These figures exclude middleware, compression, parsing and network time.
Revert 396de5a through review to restore the earlier lazy digest if needed.

## Isolated comparison

Baseline 01ad895 versus 882973a. Run the original and changed view with
Django GZipMiddleware on the same host, in the same process, and warm
each catalog first. Use RequestFactory GETs, with Accept-Encoding set to
identity or gzip. For repeats, give both views the candidate's ETag in
If-None-Match. Alternate which view runs first in 11 pairs of 25 calls.
Below are median body bytes across calls and median process CPU microseconds
per request across batches. The decoded initial bodies were identical.

| Encoding and request | Original bytes | Draft bytes | Original µs | Draft µs |
|---|---:|---:|---:|---:|
| Identity, full | 117244 | 117244 | 7.06 | 8.58 |
| Identity, matching | 117244 | 0 | 6.00 | 20.13 |
| Gzip, full | 12864 | 12873 | 2185.24 | 1953.64 |
| Gzip, matching | 12869 | 0 | 1764.15 | 22.67 |

The repeat gzip request skips compression. The uncompressed repeat costs
more CPU even though it saves the body. Small differences on full reads
are noisy. This excludes header bytes, transport, cold disk reads, shared
middleware, and actual client cache hit rates. No production extrapolation.

In a separate local HTTP/1.1 Chromium run, fetch requested the same URL
three times with an isolated profile. Replace the fixture and clear the
snapshot after the second fetch. The server saw 200, 304, 200 and the
client decoded the old, old and new station IDs as expected. An earlier
WSGI development-server run returned three 200s and timed out. Clients
that do not send a validator still receive the full response. Neither run
exercised an installed service worker or a production proxy.

## Installed service worker comparison

On 26 Dec, local headless Chromium with fresh profiles installed the unchanged
sw.js at root scope. A loopback HTTP/1.1 server used Django for the catalog,
stubbed unrelated assets and returned a forced 503 on the final catalog read.
The baseline checkout at 9f5696d had identical myapp files to main at 8589280.

| Server response | Baseline | Draft a772d51 |
| --- | --- | --- |
| Worker installation | 200 | 200 |
| Unchanged catalog | 200 | 304 with validator |
| Replacement after clearing the catalog snapshot | 200 | 200 with validator |
| Simulated provider error | 503 | 503 |

Both controlled pages read 200 JSON with IDs old, new, new. Only the final
response carried X-From-Cache equal to 1. The fixture waited for the worker
cache to contain the new ID before forcing failure. This checks the settled
cache, not a race during replacement, an actual offline device or other engines.
This browser comparison predates the Content-Length correction.

## Review and verification

Run the station validator and catalog tests, then check the service worker
with the frontend owner. Require independent review after the header fix
and CI on that head. Following an authorized release, the deployment owner
should verify an unchanged repeat, a mismatched tag and an offline station
lookup. Watch 304 counts, errors and catalog bytes. Revert the change
through review if clients see empty catalogs or stale revisions. There is
no schema migration or additional service.
