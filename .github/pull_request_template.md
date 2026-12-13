<What changes for the reader, and why? One sentence.>

**Design** · <Trace one action to its owner. What was reused or removed? Where does it commit or roll back, if applicable?>

**Documentation** · <List each updated document and the change, or explain why no update is needed.>

**Checks** · <Give the real entry point, expected success, refusal and observed results. Include reopen for writes. Explain skips.>

**Statistical guarantee** · <Target, bound or interval, assumptions and scope. If none, say why.>

**Limit** · <Main remaining risk, or one thing to inspect.>

## Review checklist

- [ ] Read the complete diff against the base and matched the agreed design to the implementation. Checked production callers and ownership.
- [ ] Verified success, refusal and any rollback or reopen through the relevant entry points. Recorded results and limitations above.
- [ ] Updated the affected guides and ran the changed examples. Checked that the diff contains no private inputs.
- [ ] Verified required checks and applicable automated review on the pushed commit. Answered every finding and confirmed no unresolved conversations.
