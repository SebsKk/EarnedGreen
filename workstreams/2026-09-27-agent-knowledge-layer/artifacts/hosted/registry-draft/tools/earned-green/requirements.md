# Earned Green: requirements

## Access

- The AI Space connection: anyone who can sign in to the Space and connect an agent gets Earned Green's
  tools with it. All of them only read guidance.
- No workspace, role or grant of its own.

## Configuration

None of its own. The service is started from inside a verified bundle with a loopback port (`--port`); it reads
no environment setting. The platform setting that names where the bundle lives is decided with the Space
connection.

## Dependencies

- Python 3.11 or newer, standard library only, on the AI Space host, reachable only on loopback.
- A bundle built and verified by the EarnedGreen repository's CI on every push to master
  (`knowledge bundle`, then `knowledge bundle --verify` before it is swapped in). A bundle that does not verify
  is refused and the previous one keeps serving.

## Cost

- No model calls and no paid services: retrieval is the catalogue and plain word search, with no embeddings.
- The only cost is the host's own compute.
