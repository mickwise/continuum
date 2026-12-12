# Review prompt plugin

Use Python 3.13, Jinja 3.1.6 and Pydantic 2.14.4. Run from the repository root.

```sh
uv run --python 3.13 --no-project --with jinja2==3.1.6 --with pydantic==2.14.4 python -B -m unittest plugins.review.test_contract
```

1. Authorize passages first. Give each a readable alias within one attempt. Keep the mapping to source versions and locations outside the model.
2. Validate a `Packet`. Send `packet.instructions()` in the trusted instruction channel and the packet as untrusted task data. Keep all four sections in the template. Do not render the data again.
3. Supply `Finding` as the typed output for a Pydantic AI worker, or use its JSON schema and `Finding.model_validate_json` with another runner. No inference adapter ships here.
4. Verify the attempt and packet version before calling `packet.resolve(finding)`. The same alias can occur in different attempts. Bind each response to the originating packet in the runner. Never accept an attempt identity chosen by the model.

This boundary validates shape and citation membership. Empty citations allow an explicit evidence gap. The reviewer must still check whether passages support the finding. A response cannot grant access, approve a claim or change the workflow.
