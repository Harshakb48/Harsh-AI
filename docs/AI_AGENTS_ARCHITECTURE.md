# MindForge AI Agents: Phase 1 Foundation

## What is an agent run?

An **agent run** is a saved record of a task a user wants an agent profile to handle. In this phase, MindForge stores the request with status `queued` and makes it available through the API. A queued run is only a record; it does not start planning or execution.

Agent data lives in the separate Django `agents` application. Existing conversations, messages, chat endpoints, and memory models are not changed by the agent API.

## Models

- **AgentRun** belongs to one user and may refer to one of that user's conversations. It stores the goal, profile key, status, optional plan and summaries, and lifecycle timestamps.
- **AgentStep** belongs to a run, has a unique sequence number within that run, and stores the description, progress status, retry count, summaries, and timestamps.
- **ToolInvocation** belongs to a step and records a tool name, JSON arguments, safe result summary, status, and timestamps. Phase 1 does not execute tools. Model validation rejects credential-like argument keys and obvious credential strings before an invocation is saved. Future tool code must continue validating arguments and must not put API keys, passwords, authorization headers, or other secrets in the arguments or summaries.
- **AgentApproval** belongs to a user and run, and can optionally refer to a tool invocation. It records an action description, approval status, and decision/expiry timestamps. Phase 1 creates no approval requests and has no decision endpoint.

Deleting a user cascades to their agent runs and approvals. Deleting a run cascades to its steps and approvals; deleting a step cascades to its tool invocations. Deleting a conversation sets the run's optional conversation reference to null, preserving the agent record. Deleting an invocation sets an approval's optional invocation reference to null. Database constraints restrict statuses to the declared values and prevent duplicate step sequence numbers within a run.

## Agent profile registry

`agents/profiles.py` contains public metadata only for:

- `general`
- `research`
- `coding`
- `data_analyst`

Each profile has a key, display name, and description. These profiles are labels for future behavior, not working specialized agents. Internal prompts and implementation details are not exposed.

## API endpoints

All endpoints require an authenticated user through the project's existing DRF session authentication. Write requests use Django/DRF CSRF protection.

- `GET /api/agents/` returns public profile metadata.
- `POST /api/agent-runs/` accepts a goal, registered `agent_key`, and optional `conversation_id`. The server verifies conversation ownership and assigns the owner and `queued` status. It returns the created run with HTTP 201.
- `GET /api/agent-runs/` lists only the signed-in user's runs.
- `GET /api/agent-runs/<id>/` returns an owned run, its steps in sequence order, safe tool invocation summaries, and that run owner's approvals. Tool invocation arguments are not returned.

Client requests cannot set the owner, status, plan, result/error summaries, or timestamps. Unknown profile keys and conversations not owned by the caller are rejected. A resource ID alone never grants access.

Plan decisions, cancellation, approval decisions, worker status transitions, and tool execution are intentionally not available in Phase 1.

## Status lifecycle

The models define these possible run statuses:

`queued → planning → awaiting_plan_approval → running → waiting_approval → running → succeeded`

Runs may also end as `failed` or `cancelled`. Steps define `pending`, `running`, `succeeded`, `failed`, and `skipped`. Tool invocations define request, approval, execution, and result states; approvals define `pending`, `approved`, `rejected`, and `expired`.

**Implemented now:** model fields and status constraints, plus API creation of a run in `queued` state and read-only listing/detail responses.

**Not implemented now:** any status transition, background worker, planning, approval workflow, tool invocation, retry handling, or execution. No code changes a run from `queued`.

## Planned later phases

1. Add a validated Gemini planner that can propose a structured plan without running it.
2. Add an orchestrator/worker that persists bounded step transitions and errors.
3. Add a strict tool registry and manual Gemini function-call handling, with typed argument validation.
4. Add user approval and cancellation endpoints before external or destructive actions.
5. Add a frontend workspace that submits goals and displays persisted progress.
6. Add web/document search only after providers and user-owned document storage are configured. Do not add unrestricted shell or in-process Python execution.

Those later phases should continue to use the existing authentication and user-specific memory rules. Gemini planning, Gemini function calling, task execution, workers, and tool integrations are **not implemented in Phase 1**.
