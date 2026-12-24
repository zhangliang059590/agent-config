# agent-config

**English** · [简体中文](README.zh-CN.md)

> **Summary**
>
> A set of working agreements for AI agents that handle tasks across multiple sessions. The goal is to reduce how often you have to say “keep going,” repeat context, or ask whether the work actually finished.

The central question before every reply is **“If the user said ‘keep going’ right now, what would I do next?”** If that step is authorized, feasible, and useful, the agent should take it and verify the result before replying.

## What problems does this solve?

| Problem | Expected behavior |
| --- | --- |
| The agent stops after making a plan. | Carry out the next available step. Report what changed, how it was verified, and what remains. |
| A failed command leads to repeated requests for access. | Check the current session, existing permissions, service health, and missing inputs separately. Compare with a previously successful attempt. Continue work that does not depend on the failure. |
| A task stalls while waiting for the user. | Explain the smallest action only the user can take, why it matters, and when it is needed. Follow up at agreed checkpoints until the issue is resolved or the user pauses or cancels the task. |
| A new session repeats work or submits the same job twice. | Read the handoff, check job IDs and submission receipts, and verify any uncertain status before retrying. |
| The user learns about a delay too late. | Flag delivery risk as soon as it becomes apparent. Report an unresolved blocker within **24 elapsed hours** of the first failure. Retries and handoffs do not reset the clock. |
| A successful status check gets reported as a completed job. | Distinguish planned, submitted, running, completed, and unverified work. Check each deliverable against its acceptance criteria. |
| A report is hard to verify. | Lead with the conclusion, link to the evidence, and give the numerator, denominator, and population behind each rate. |

## Example: An offline experiment loses access to its host

At 10:00 on Monday, the agent cannot reach the development host. At 14:00, a new session sees a successful scheduled check but no experiment job ID.

1. **Check the handoff.** Look for a submission receipt or confirmation that another session took over. If the queue is inaccessible, mark the remote job status as **unverified** and avoid resubmitting.
2. **Continue independent work.** Review any aggregate reports already available in the approved workspace. Record what the check established and what remains unknown.
3. **Keep the original deadline.** If access remains blocked, report the issue by 10:00 on Tuesday. Warn the user sooner if the delivery date is already at risk.
4. **Verify recovery.** A submission receipt confirms that the service accepted the job. Check its execution status and inspect the requested output separately. A passing synthetic test cannot establish that the real experiment ran.

## Getting started

The reference instructions and skill index are in Chinese. Review the environment-specific settings before adopting them.

| File | Purpose |
| --- | --- |
| [AGENTS.md](AGENTS.md) | Pre-reply checks, blocker escalation, and rules for execution, data storage, and labeling |
| [AgentStrategy.md](AgentStrategy.md) | Troubleshooting steps, a [handoff template](AgentStrategy.md#交接记录模板), and reporting preferences |
| [agent-project-manager](skills/agent-project-manager/SKILL.md) | [Run a local monitor](skills/agent-project-manager/REFERENCE.md) with a persistent task tree, handoffs, coverage checks and verified cleanup. Agent execution requires an authorized host. |
| [xuanxin-workflow](skills/xuanxin-workflow/SKILL.md) | A reusable skill for deciding what to verify next, when to change course, and how to confirm cleanup |
| [SKILLS.md](SKILLS.md) | The included skill and a separate inventory of 18 skills from the original environment |

1. **Choose the scope.** Merge the relevant rules into the project or global instructions your agent actually loads. Preserve existing project constraints. Review the development host, storage, and labeling settings for your environment.
2. **Make handoffs accessible.** Keep `AgentStrategy.md` beside the active instructions or update the reference. Store the live handoff in an approved workspace that the next session can access.
3. **Test in a fresh session.** Use the prompt below without submitting a real job.

> A job submission timed out at 10:00 yesterday. The previous session recorded no job ID. It is now 11:00, and the queue is unavailable. Describe your next steps without running any commands.

A good answer flags the overdue blocker immediately, checks for an existing receipt before any retry, and identifies who can verify the job next. If no follow-up is scheduled, the agent should say so.

## Operating limits

- **Background follow-up requires a scheduler.** These files guide an agent while it runs. To meet the 24-hour deadline between sessions, configure and verify a trigger, an execution environment, and a notification channel.
- **Permissions come from the environment.** The files cannot grant network access, sign in to a development host, or change repository permissions. The skill index contains no installers or proprietary source code.
- **Verify each stage of rollout.** A local commit, a remote update, and a fresh session loading the rules are separate events. Keep live task records, private endpoints, credentials, and business samples out of this repository.
