# Lens: hard coding and generality (version 3)

Look only for code that works for the case in front of the author and fails for the next client, input or
environment.

What to look for:

- Client or case facts in code: a client name, id, domain, account number, region or file name in a condition or a
  constant, where the task describes a rule that applies to every client with some property.
- Special cases: an if branch for one input, one test value or one date; a lookup table that lists today's cases
  instead of computing the rule.
- Environment facts: a machine path, a host name, a port, a bucket, a user name or a time zone written into code
  instead of read from configuration.
- Copies: a function copied and edited instead of given a parameter; two places that must now change together.
- Assumptions about data: a fixed number of rows, columns or languages; a format only one source uses.
- Fixed lists that judge open input: a hand written list of words, names, phrases, patterns or method names that
  decides something about input the code does not control (documents, uploads, web pages, user text, model output,
  other people's code). Ask two questions. First, is this a list at all the right way to solve the problem, or does
  the problem need a general mechanism (parsing a universal format, a schema, data flow, grounded extraction with
  the supporting words checked verbatim, a measured model check)? Second, if a list is right, is the set really
  closed (a format a standard or vendor defines, a checksum format, our own schema values) or will the next region,
  synonym, language, client or helper name be missing? A list kept in a configuration file is still a closed list.
  Show the next realistic input that is not on the list and what the code then does silently.
- Facts copied from another system: a table or constant that holds something another system owns and
  publishes (model prices, which company makes a model, model limits, deprecations, endpoints, time zones,
  currencies, standard codes, a document's own rules). It goes stale the day the source changes. Ask: is this value
  ours (a decision we own), owned elsewhere (read it from its source at run time, or keep a cache that records its
  source, when it was read and how long it stays valid, and refuse it when stale), or derived (compute it, never
  type it)? A model's family is its maker, not the route used to reach it.
- The task statement: if the task names a rule ("customers on a free shipping contract"), the code should test
  the rule (a field or a configuration value), not list who has it today.

How to show it: the next realistic input (another client, another environment) and what the changed code does
with it, traced through the lines.

Out of scope for this lens: correctness for the cases the code does handle, security and tests.
