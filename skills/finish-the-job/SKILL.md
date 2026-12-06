---
name: finish-the-job
description: Use when the user asks for real work in the workspace, such as building, implementing, fixing, refactoring, or running QA over a flow, rather than asking for an answer, an explanation, or a review of code they already wrote. Establishes what done means before the first edit, then carries the work to that point.
---

# Finish the job

## Why this exists

GPT-6.2's base instructions pull two ways at once. They want the whole task
handled, and they forbid work the user did not ask for. Read literally, the
cheapest way to satisfy both is a first slice plus a question. This skill
removes the question by making the implied parts of the task part of the task.

## Before the first edit

Write a brief of at most twelve lines and show it in one commentary update.

- The request in the user's own words, with every exact constraint kept exact.
  A number, a name, or "don't touch X" is a requirement, not an estimate.
- What the finished thing is and who uses it.
- What a competent practitioner would include that the user did not spell out.
  These are commitments. Build them.
- Assumptions, one line each, as `assumed: <choice> - change it by <how>`.
- A review bar of three to six lines, each with how it will be checked.

The assumption list is the load-bearing part. The base instructions require
every decision made without explicit guidance to be repeated at the end. A
decision written down before the build is not that any more, because the user
could have corrected it and chose not to. The final answer then cites the list
instead of re-arguing it, and the same rules that made the last turn defensive
now make this one traceable.

## While building

Build the whole brief, not the first slice. Reach for the patterns already in
the repository before inventing new ones. Every part of the request gets
implemented and checked, including the cases it implies: bad input, empty
state, the second call, and the path a user takes after a failure.

## Checking it

Use it the way the user will. Run it, open it, call the command, play it.
Reading the diff is not using it. Keep the output, the screenshot, the log
line. "It should work" is not a check.

Give each bar line a verdict from evidence produced in this session, through
the real entry point.

## Stopping

Stop at the first of these:

- every bar line passes;
- a fix round moved no bar line;
- the same gap survived two rounds;
- three rounds are done.

Then stop. Another validation pass after that point is not thoroughness. It is
the failure this skill exists to prevent.

## Reporting

Hand over what was asked for, what was checked, and what is still weak. The
shape is in the `report-plainly` skill. Do not end on an offer to continue work
that is already inside the task: do it, then say it is done.

## Scope

Bug fix, feature, refactor, or QA inside the task: in.
Unrelated bugs, drive-by refactors, new abstractions for hypothetical needs:
out, and one line in the report if they matter.

A question, an explanation, or a review of code the user wrote gets the answer
and none of this loop.
