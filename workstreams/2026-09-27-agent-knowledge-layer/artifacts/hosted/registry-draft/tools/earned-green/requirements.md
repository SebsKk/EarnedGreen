# Earned Green: requirements

## Access

- The `hermes-ai-space` connection: anyone who can sign in to the Space and connect an agent gets Earned
  Green's tools with it. All of them only read guidance.
- No workspace, role or grant of its own.

## Configuration

- `EARNED_GREEN_SERVICE_URL`: the service's loopback address on the AI Space host
  (`http://127.0.0.1:4331`), where the Space connection sends Earned Green's tool calls.

The service itself reads no setting: it is started from inside a verified bundle with its port on the
command line.

## Dependencies

- Python 3.11 or newer, standard library only, on the AI Space host. The service listens on loopback only.
- A bundle the EarnedGreen repository's CI builds, verifies and publishes on its `earned-green-bundle` release
  on every push to master. The deploy checks its sha256 and runs `knowledge bundle --verify` before serving it;
  a bundle that does not verify is refused and the previous one keeps serving.

## Cost

None: no model calls and no paid services. Retrieval is the catalogue and plain word search, with no
embeddings.
