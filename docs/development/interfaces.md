# Application interfaces

Use the [project operation](../project-operations.md) as the current example. Desktop guidance below applies when building a client. Keep planned interactions distinct from installed features.

## Follow one objection

| Step | Owner | What to check |
|---|---|---|
| Host starts | [Bootstrap](../../continuum/app/bootstrap.py) and [authentication](../../continuum/app/auth.py) | The host supplies the workspace path and access policy. Startup opens the shared database owner. It creates no project. |
| Submit | [Route](../../continuum/app/projects/routes.py) or [CLI](../../continuum/app/projects/cli.py) | Accept transport values, call one named operation and present a typed result. No SQL or scientific decisions. |
| Decode | [Transport](../../continuum/app/projects/transport.py) and [payloads](../../continuum/app/projects/payloads.py) | Use one validation path. Reject repeated JSON keys before decoding discards them. Keep ordered evidence and exact text. |
| Decide | [Service](../../continuum/app/projects/service.py) | Apply the rules for one action inside its [transaction](persistence.md). Return typed values or an actionable feature error. |
| Persist | [Repository](../../continuum/app/projects/db/repository.py) | Resolve the target and optional distinct counterclaim in the selected project, using the same borrowed session. Store the objection and its passages together. |
| Recover | Client | Keep unsaved text on refusal. Distinguish invalid input, conflict, an uncertain write and explicit recovery. Reopen before retrying an uncertain write. |

Test the same body through both clients. Show the original and later evidence, including repeated passages. Change just the target ID and prove no additional objection exists. Never include private record contents in logs or diagnostics.

## Client rules

- Put an action in the screen where the user makes the decision. Give it one discoverable entry. Close exits a dialog. Show Back only for a real prior view. Restore the invoking control, filter and scroll after returning.
- Use shared values for spacing, type, panel edges, target sizes and end padding. At narrow and wide sizes, reach the final citation by keyboard with visible focus, clear of sticky controls. Test long evidence, zoom, reduced motion and empty, loading, failed, stale and offline states.
- Lead with the current decision, its date and the action available. Put qualifications beside the relevant evidence. Label saved assignments, current execution and unknown status separately. A last update needs a time and source. A scheduled check needs a receipt to count as delivered.
- Bind controls to record and revision IDs. If replacement fails, clear the rejected selection and prevent stale attribution. Cancelling the chooser preserves the current view. A late response cannot overwrite newer work.
- Use [plots](research-tools.md#figures) only when they help answer the question. Keep the exact values accessible. Treat imported text and rendered formulas as data.
- Obtain changing choices and limits from the authorized provider. Show the source and age. If unavailable, expose the unknown state and keep local work usable. Viewing or selecting an integration grants no permission to call it.

Verify the actual packaged client and a fresh restart for native claims. Browser checks cover the browser paths exercised. See [verification](verification.md).
