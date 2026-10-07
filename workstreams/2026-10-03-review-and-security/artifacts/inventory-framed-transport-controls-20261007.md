# Inventory framed transport controls

The generic transport and exact proxy controls conform within their registered scopes. Real database timeout and cancellation remain unverified.

The cached Perl runtime imports were available in an isolated helper. Raw transport attempts 01 and 02 executed no controls because setup failed. Attempt 03 completed PR01, then failed PR02 because host physical stdout EOF was withheld while the reverse connection remained open. Six remaining observations were unexecuted. Exact owned resources were removed. That raw transport result remains failed.

A separate framed protocol was then defined under our own change control. It carries bounded data frames and one semantic EOF frame per direction. Both decoders validate the whole stream through physical EOF. The helper has no database packet logic. The host maps semantic EOF to TCP half closure after every preceding byte has been sent.

The framed adapter fixture completed 43 observations in 46.110 seconds. These cover 34 host and helper codec observations, eight native transport observations and one named host shutdown mutation. FN06 deliberately exercises the idle failure path. Its expected failure is part of the registered control, not a successful connection. The shutdown mutation produced its named failure while exact late reverse bytes and normal closure still conformed. There were 52 fresh process receipts and no cleanup errors.

The exact OwnedDatabaseProxy class then completed four positive journeys and one shutdown suppression mutation. The journeys cover client closure first, server closure first with late reverse data, concurrent binary duplex and one empty connection barrier schedule. The mutation produced host_client_semantic_eof_withheld before late reverse data was sent. Every session then had both semantic EOFs, completed stdout and stderr, CLI exit zero and one completed full close before forced teardown. Ten fresh process receipts were checked. Prior adapter receipts are separate evidence.

The owner requested GPT 6.1 Sol at medium for verification. That verifier independently adjudicated both framed fixtures and selectively confirmed each exact helper was absent. Thread and process completion are builder receipts. This is verification within the same model family, not independent evidence from another model family.

## Evidence

Raw failure: inventory-raw-perl-transport-results-20261007.json. Canonical index SHA256 714154912c71922ce7cefb5ea564f541c14717b68a6f6d012353b959ea4d3a85.

Framed adapter: inventory-framed-adapter-results-20261007.json. Canonical index SHA256 3b8d616ba8ef5e0d6cd33e63e61f89c57162811169ea9550060123bd99cf3e1b. Result review SHA256 ec50a9103d3a390d2c1ea3582ba3b2475f987e5695beb0b9132716f37ee0aa2c.

Exact proxy: inventory-framed-proxy-results-20261007.json. Canonical index SHA256 ee781f41d619f0bd20690b9bc0b8d3a10254689391da215407239a209d981412. Result review SHA256 28aef06a3acf286df67d5086e98eca73ac13aa26b03d9d56787bf5bd57f05c87.

## Remaining work

The prior real database run remains incomplete. Its 13 second outer cancellation and forced pool termination do not prove the ten second source deadline. The replacement database runner is being reviewed before execution. It preserves the six application hashes, frozen observer oracle, ten second source deadline, twenty second query, thirteen second outer request bound and ten second normal pool close.

The 43 adapter and five exact proxy observations do not prove database cancellation, complete application imports, provider behavior, TLS, deployed CI or secure AI writing outcomes. A greater than 25 second slow drain counterexample remains unverified. One empty barrier schedule does not establish exhaustive race coverage. Full regression and forbidden evaluation coverage remain unverified. No product policy, Stable file or production service was changed.

M2 remains open. M3 has nine of thirteen selected source files measured with four SQL rules. Finding correctness is still unadjudicated. M4 remains preparation only. M5 still requires principal AI writing and review outcomes. No SOTA or reliable secure coding claim is made.
