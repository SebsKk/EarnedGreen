# Earned Green: requirements

## Access

- Earned Green's guidance tools come with the `hermes-ai-space` connection; there is nothing extra to request.
- They only read the card catalogue.

## Configuration

- `EARNED_GREEN_SERVICE_URL`: the service's loopback address on the AI Space host
  (`http://127.0.0.1:4331`), where the Space connection sends Earned Green's tool calls.
- `ORG_GITHUB_READ_TOKEN`: the organisation's read-only GitHub token (a GitHub secret of this repository, passed
  to the server by the deploy), which the deploy uses to download the bundle from the private EarnedGreen
  repository. Never printed, never on a command line.

The service itself reads no setting: it is started from inside a verified bundle with its port on the
command line.

## Dependencies

- Python 3.11 or newer, standard library only, on the AI Space host. The service listens on loopback only.
- A bundle the EarnedGreen repository's CI builds, verifies and publishes on its `earned-green-bundle` release
  on every push to main. The deploy checks its sha256 and runs `knowledge bundle --verify` before serving it;
  a bundle that does not verify is refused and the previous one keeps serving.

## Cost

None: no model calls and no paid services. Retrieval is the catalogue and plain word search, with no
embeddings.
