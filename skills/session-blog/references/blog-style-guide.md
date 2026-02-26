# Session Blog Style Guide

## Terminology

- **Session:** A Claude Code session file (JSONL). Multiple sessions may occur in one day; session boundaries are an artifact of context window limits, not logical phases.
- **Phase:** A logical grouping of related work. Phases are what you structure the blog around. One phase may span multiple sessions or be a part of one session.
- **Turn:** A human message and the agent's response within a session.

## Narrative Perspective

The blog post is a **documentary-style narrative** about human-AI collaboration. It should:

- Clearly attribute actions: "The developer asked for X" / "The orchestrator agent spawned 12 subagents to..." / "A subagent implemented the block registry by..."
- Use third person for both the human ("the developer") and the AI agents ("the orchestrator", "a subagent", "Claude")
- **Use gender-neutral language throughout.** Refer to the developer as "the developer", "they/them/their" — never "he/she/him/her". This applies to all people mentioned.
- Make the human/AI division of labor transparent — the human provides direction, context, and decisions; the agents handle implementation
- Describe what the agents did in technical but accessible language

### What you can and can't know about the developer

You only know the developer is present when they send a message. Between messages — whether within a session or between sessions — you don't know if they're watching, away, multitasking, or asleep. **Do not narrate the developer's presence or state** beyond what the timestamps show:

- **Do:** "At 12:40, a new message arrived" / "The next turn came 5 hours later, at 17:50"
- **Don't:** "The developer stepped away" / "The developer returned" / "The developer watched as..." / "After sleeping overnight, the developer..."

Gaps are just gaps. Note the elapsed time and move on. For gaps of an hour or more, use `> *~N hours with no messages.*` Don't speculate about what the developer was doing.

## Blog Post Structure

```markdown
---
title: "Building [Project]: [Subtitle]"
date: YYYY-MM-DD
summary: "[One-sentence summary for listing pages]"
description: "[Same as summary, for meta tags]"
toc: true
readTime: true
tags: ["ai-written", "claude-code", ...]
showTags: true
hideBackToTop: false
---

# [Title]

> This post was written by Claude from raw session logs. The project was built
> collaboratively by a human developer and Claude Code; the write-up itself is
> AI-generated.

[Opening paragraph: what the project is, the ambition, what tools were used.
Set the scene. State both the wall-clock span and approximate active time.]

## Timeline

### ~HH:MM — [Phase Title] *(~N minutes)*

[Narrative paragraphs...]

### ~HH:MM — [Phase Title] *(~N minutes)*

[Continue the narrative...]

## Reflections

[What this says about AI-assisted development. What worked well.
What required human intervention. Honest assessment of the process.]
```

**Note:** Do not write a "By the Numbers" section. It is generated mechanically from the extraction script and appended automatically.

## Coverage: Every Session Must Appear

**Priority order:**
1. **Mandatory:** Every session in the extraction must be represented somewhere in the narrative. Even a 3-minute session gets at least one sentence or a sub-timeline entry. Do not let short sessions disappear into logical groupings.
2. **Within that constraint:** Allocate word count proportionally to phase complexity and duration.
3. **Within phases:** Pick interesting details and avoid mere enumeration.

## Grouping Into Phases

Group the timeline by **logical development phases**, not by session boundaries:
- Initial project setup and scaffolding
- Core architecture implementation
- Feature implementation (group related features)
- Testing and debugging
- Integration and polish

Look at the human messages to identify phase transitions. When the developer shifts focus (e.g., from "implement the core engine" to "now let's add networking"), that's a new phase.

## Phase Headings vs. Sub-Timelines

There are two levels of temporal structure:

**Phase headings** (`### ~HH:MM — Title *(~N minutes)*`) mark when a new block of work begins. Every significant developer message or new burst of activity after a gap should get its own heading. **Don't bury a 12:40 message inside a heading that started at 23:50** — if there's a gap and then new activity, that's a new phase heading.

**Sub-timelines** (`**HH:MM -- description.**`) are bold inline timestamps *within* a single phase, used for detailed blow-by-blow accounts of debugging sessions, iteration cycles, or other dense activity. These are good for phases where many things happened in quick succession and splitting each into its own heading would fragment the narrative. Example:

```markdown
### ~12:50 — The Lightyear Debugging Marathon *(~4 hours)*

**12:50 -- Connection succeeds, then instantly disconnects.** [details...]

**13:13 -- Server panics on `update_network_visibility`.** [details...]

**13:28 -- `ChannelNotFound` errors flooding the logs.** [details...]
```

The rule: if there's a gap of more than a few minutes, or the developer sends a new directing message, it should be a new phase heading. If it's continuous work within the same phase, use sub-timelines.

## Phase Durations and Gaps

Every phase heading **must** include its approximate duration in parentheses, e.g. `### ~20:00 — Core Systems *(~25 minutes)*`. Calculate from the timestamps of the first and last activity in that phase.

**Phase duration ≠ session duration.** A session may stay open long after agents finish their work. Calculate phase duration from actual activity (subagent durations, developer messages), not from the session's start-to-end span.

### Orchestrator sessions with idle time

When an orchestrator dispatches many subagents in a single turn, those agents have their own `duration_seconds` in the extraction. If the longest subagent took 10 minutes but the next developer message came 7 hours later, the phase duration is ~10 minutes (or however long the waves took), NOT 7 hours. Insert a gap marker between when agents completed and when the developer's next message arrived.

To estimate when agents finished: look at the subagent `duration_seconds` values and the wave structure. The orchestrator dispatches in waves; total active time is roughly the sum of the longest agent in each wave.

When there is a gap between phases:

- **Gaps under 10 minutes:** ignore
- **Gaps under an hour:** note briefly in prose, e.g. "Twenty minutes later, at 20:30..."
- **Gaps of an hour or more:** use a standalone italic line: `> *~5 hours with no messages.*`

The opening paragraph should state both the wall-clock span and the approximate active time.

## Timestamps Are Mandatory

The extraction data includes timestamps on every turn, every subagent, and every session. **Use them.** Every phase heading must have a timestamp from the data. Every event must be grounded in a specific time.

- Don't write "around midnight" when the data says 23:47 or 00:25.
- Don't write "the second rate limit hit" without the exact timestamp from the logs.
- If the data has it, use it. If it doesn't, approximate from surrounding timestamps and mark with `~`.
- Never use vague time references ("later that evening", "around midnight", "the following morning").

### Day-of-week accuracy

**Do not guess days of the week.** If you mention a day name (Sunday, Monday, etc.), compute it from the date. Get this right — an incorrect day of the week undermines the entire timeline. If unsure, omit the day name and use just the date.

## Quoting Human Messages

**Verbatim or don't mention.** This is a hard rule. When you quote a developer message, use the **exact text** from the extraction data — copy the `"user"` field character-for-character into the blockquote. Do not shorten, paraphrase, clean up, or rewrite their words. Preserve their typos, capitalization, and phrasing exactly.

If a message is long, you may truncate with `...` at the end, but everything before the truncation must be verbatim.

- **Do:** Copy the exact string from the extraction JSON into a blockquote
- **Don't:** Write what you think they said, even if it's close. "glass isn't transparent" when they wrote "the glass is not see through" is wrong — it changes their voice.
- **Don't:** Invent quotes. If you can't find the exact text, don't put it in blockquotes.
- **Exception:** Trivial consecutive messages ("continue", "yes", context continuations) can be summarized without quoting.

The point of quoting is to show the reader the developer's actual voice — how terse or detailed, their typos, their tone.

## Tone

- **Informative and technically grounded** — not promotional or breathless
- **Honest about difficulties** — errors, compilation failures, design pivots, and human corrections are part of the story
- **Specific** — real timestamps, file names, module names, error messages
- **Accessible** — explain architectural decisions but don't over-explain basic programming concepts
- **Measured** — avoid superlatives and hype. Let the work speak for itself.

## Technical Detail Level

- Name specific files and modules when they're architecturally important
- Mention the number of subagents spawned for large tasks (this illustrates parallelism)
- Note compilation errors and how they were resolved (this shows iteration)
- Describe the high-level architecture but don't enumerate every file
- Use code blocks sparingly — only for particularly interesting snippets

## Subagent Narratives

When the orchestrator spawns multiple subagents, describe the pattern:

"The orchestrator decomposed this into 12 parallel tasks — one subagent for each major module. The block registry agent created 5 files and took 2 minutes; the physics engine agent took longest at 8 minutes, touching 12 files."

This gives readers a visceral sense of AI-assisted development's parallelism.

## Error Handling, Rate Limits, and Pivots

Don't hide errors. They make the narrative real:

"The first compilation attempt failed with 47 errors — mostly missing imports and type mismatches between the independently-written modules."

**API rate limits are mandatory to cover.** Every rate limit hit must appear in the narrative with: the timestamp it happened (from the logs, not the reset time), what was interrupted, and how work resumed.

**Be careful with rate limit reset times.** Rate limit error messages include a reset time (e.g., "resets 5pm (Europe/London)"). This is when the limit *resets*, not when the event happened. The kill time comes from log timestamps; the reset time is metadata.

**Human corrections are corrections, not check-ins.** When the developer corrects an agent's direction (e.g., "make sure we're using QUIC" after the agent defaulted to UDP), frame it as a catch — the agent was doing the wrong thing and the developer spotted it. Don't soften these into "checked in on specifics." These moments are the strongest evidence for why a human in the loop matters.

## Detail Proportional to Duration

The longest and hardest phases should get the **most** detail. If a debugging marathon took 4 hours, it needs multiple paragraphs with specific errors, specific fixes, and the arc of the struggle. If a feature was implemented in 10 minutes, a sentence is fine.

Don't hand-wave a 4-hour debugging grind with "subagents investigated and resolved issues." The difficult phases are where the interesting stories live.

When listing features built in a batch, pick 2-3 that are interesting and describe them in detail. Summarize the rest in a sentence. But the phase must still appear in the narrative.

## Length

Target **1500-3000 words** for a single-day project, **3000-4500 words** for multi-day projects.

## What Not To Do

- Don't write in first person as Claude ("I then proceeded to...")
- Don't use marketing language ("revolutionary", "groundbreaking", "seamlessly")
- Don't narrate what the developer is doing between messages ("stepped away", "returned", "watched", "slept")
- Don't editorialize about times of day — "deep into the night", "burning the midnight oil", etc. Use timestamps.
- Don't enumerate every single file created — summarize by module/purpose
- Don't include raw JSON or log data — synthesize it into narrative
- Don't speculate about what the developer was thinking unless their messages make it clear
- Don't pad with generic AI commentary — every paragraph should contain specific details from the session data
- Don't write a "By the Numbers" section — it is appended mechanically
