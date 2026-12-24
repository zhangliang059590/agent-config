# Project manager runtime

## Install and resume

Copy the entire `skills/agent-project-manager` directory into a supported skill location. Point the agent at SKILL.md if discovery is unavailable. Run the CLI on an approved POSIX host with Python 3.6+ and SQLite. Prefer a supported Python release. Keep state outside the source checkout. Use one state directory per trust boundary. The database and history contain plain text. Keep sensitive documents in their approved stores and record safe references only.

From this directory, the following example uses a disposable private state directory. For a real project reuse a stable private location across sessions. Set the check and deadline to real times with offsets.

```sh
export AGENT_PM_HOME="$(mktemp -d)"
project_manager_cli() { python3 -B bootstrap.py "$@"; }
project_manager_cli init demo --goal 'Verify a candidate and account for temporary resources' --owner lead
project_manager_cli apply demo --version 0 <<'JSON'
[
  {"op":"require","id":"impact","accept":"Measure the intended outcome against a control"},
  {"op":"require","id":"disposition","accept":"Decide whether to keep or stop the trial"},
  {"op":"task","id":"measure","requirement":"impact","owner":"analyst","purpose":"Compare like populations","state":"ready","action":"Verify denominators and exposure dates","check":"2030-01-01T09:00:00Z","deadline":"2030-01-02T09:00:00Z"}
]
JSON
project_manager_cli show demo
project_manager_cli tick
project_manager_cli inbox
project_manager_cli handoff demo --host generic --role reviewer
```

Expect `missing_path/disposition`. Add the missing task before starting the trial. Report coverage can be checked separately. This example deliberately omits the missing path and exits 3.

```sh
echo '{"task/measure":"Review booked","review_required/demo":"Independent review pending"}' | project_manager_cli gate demo --version 3
```

## Connecting an agent

A host loads [manager](prompts/manager.md), [executor](prompts/executor.md) or [reviewer](prompts/reviewer.md) by requesting a JSON handoff. Use `--host codex`, `--host claude-code`, `--host openclaw` or `--host generic`. Host selection labels the handoff and checks CLI presence. These modes share one JSON protocol. They do not install or authenticate the host, spawn agents, or grant tool access.

For independent review, give a separate authorized reviewer the original request and the goal first. Ask for the missing acceptance conditions before showing current work. Then provide the full packet and check evidence. Record the real reviewer's identity, verdict and evidence through the manager. Role names are advisory identifiers, not authentication. Untrusted sessions must not share write access.

For scheduled work, configure the approved host to read `health`, then `tick`, `inbox` and the relevant handoffs at each check. Use `start` to recover a stopped monitor only when background work is approved. Check the previous receipt before dispatching. Run permitted actions, verify their output, write transitions, then run the report gate. A stale monitor or failed check needs explicit recovery. Avoid duplicating periodic jobs.

## Protocol

Run `show PROJECT` before modifying state. Submit a nonempty array of JSON objects on stdin to `apply PROJECT --version N`. A batch is atomic. Each operation increases the revision by one. A stale revision rejects the batch. Read `history PROJECT` before retrying after an uncertain response. CLI errors exit 2. Identifiers use ASCII letters, digits, dots, underscores and hyphens, beginning with a letter or digit. Timestamps use ISO 8601 with whole seconds and an explicit UTC offset or Z.

| Operation | Data beyond op | Effect |
| --- | --- | --- |
| require | id, accept | Register an outcome separately from its implementation. |
| task | id, requirement, purpose, owner, state, action, check, deadline | Optional parent, proof, wake and stale_seconds. A parent must already exist. |
| advance | id, state, action, check, proof | Optional progress=true with new evidence. Include reason to change deadline. Waiting requires wake. Leaving a decision requires decision_receipt. |
| assign | id, owner, receipt | Confirm a new owner without resetting progress. |
| claim | id, worker, receipt, until | Acquire a single execution lease before dispatch. Supply worker on the next advance or completion. Persist external run IDs immediately. |
| recover | id, confirmed_stopped=true, proof | Clear an expired lease only after confirming the prior run stopped. Unknown runs stay under review. |
| resource | id, task, owner, check, exit, proof | Register a temporary allocation and its exit condition. |
| recheck | id, check, proof | Record a verified resource observation. |
| release / transfer | id, proof, accepted_by for transfer | Record confirmed release or accepted handoff. No external change is performed. |
| inventory | observed (array of IDs), proof | Compare a fresh full inventory of this project's active temporary resources to the register. An absent resource still needs release evidence. |
| done / retire | id, proof, reason for retire | Close a task or retire a failed path. A decision requires decision_receipt. A retired path cannot satisfy an unmet requirement. |
| review | reviewer, verdict, proof | Use pass or changes. Any subsequent work invalidates a previous pass. |
| close | proof | Require covered outcomes, current independent review, terminal tasks and resolved resources. |

Open task states are ready, running, waiting, blocked, decision, failed and paused. A failed attempt needs recovery or explicit retirement. Respect paused work. A decision entry never authorizes the action. A canceled project may remain paused with its verified disposition recorded if acceptance is impossible.

`gate PROJECT --version N` takes a JSON map of item keys to nonempty internal status notes. Send `{}` for the required keys. It checks coverage of open tasks, active resources and unmapped findings, not the accuracy of the notes. A successful gate does not close work. Use the actual review process to judge evidence and check that the public summary covers material risks.

## Monitoring and recovery

`boot` combines init/resume with `start`. Start a single monitor per state directory with `start --seconds 300`, or run `serve` under an external supervisor. A second start uses the running interval. `health` reports lock and heartbeat. `stop` requests a cooperative shutdown of the shared monitor. Restart after package upgrades, and verify a new heartbeat. No OS startup entries are installed. For a restricted host run `tick` at existing checkpoints instead.

The monitor reconciles outstanding issues in SQLite and deduplicates them until resolved. It never runs shell commands from task data, contacts users or calls a model. A local lock cannot coordinate separate hosts or make external side effects atomic. Keep all writers on one host with local storage. Back up SQLite using its online backup API in a restricted directory. Do not put state, logs or project examples in a public repository.

Run regression checks with `python3 -B -m unittest discover -s tests -v`. The scheduler test starts and stops a monitor in an isolated temporary directory.
