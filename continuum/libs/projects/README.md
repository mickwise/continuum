# Keep a research project

A private SQLite workspace can hold several projects. Each project keeps its own claims, passages and objections. Two projects can share a name. Use the project list to find the right ID.

## Follow an argument

Suppose a trial log records a noon start and the schedule allows an hour. You conclude the trial ran until one. Save the premise, the inference and the conclusion, along with both supporting passages. Each passage includes the source, version, location and exact text.

A later log shows the trial stopped at 12:10. Add an objection to the **inference**. Keep its evidence with it. If you have a different explanation, record it as a claim and link it to the objection as a counterclaim.

Reopen the project to see the original argument alongside the challenge. You decide what the evidence supports. A project with no objections may simply be waiting for review.

## Use your project

Follow the [installation and operating instructions](../../../docs/project-operations.md). The command line and HTTP application share the same workspace. Your local host supplies access to the HTTP application. Keep the file and its backups private. Save only passages you have permission to retain.

## Recover an interrupted write

Keep the file and all its SQLite companion files together. First read the saved history to see whether the write committed. If the application asks for recovery, close other connections and follow the [recovery procedure](../../../docs/project-operations.md#recovery). Inspect the result before retrying. An interrupted write can finish even when you never receive its reply.
