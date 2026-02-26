---
name: session-blog
description: Generate a documentary-style blog post from Claude Code session logs. Extracts session history for a project and date range, then writes a narrative markdown post documenting the human-AI collaboration journey. Invoke with project name and date range as arguments.
disable-model-invocation: true
---

# Session Blog Generator

Generate a documentary-style blog post from Claude Code session logs.

## Usage

```
/session-blog <project> <from-date> <to-date>
```

Example: `/session-blog voxelbox 2026-02-22 2026-02-23`

## Instructions

Follow these steps exactly, in order.

**Important:** All script paths below are relative to this SKILL.md file's directory. Before running any scripts, determine the absolute path to the directory containing this SKILL.md (referred to as `SKILL_DIR` below). You can find it by searching for this file or using the path from which you read these instructions.

### Phase 1: Extract

Run the extraction script to produce condensed JSON and a pre-formatted stats block:

```bash
python3 SKILL_DIR/scripts/extract.py \
  --project <PROJECT> \
  --from <FROM_DATE> \
  --to <TO_DATE> \
  --output ./extractions/
```

The script prints two paths to stdout: the JSON extraction file, then the stats markdown file. Capture both paths.

If the script fails, report the error to the user and stop.

### Phase 1b: Build Working Notes

For large extractions (many sessions/subagents), the JSON may exceed what fits in context. Build working notes — a structured markdown summary optimized for blog writing:

```bash
python3 SKILL_DIR/scripts/build_working_notes.py <extraction.json> ./extractions/<project>-working-notes.md
```

This produces a markdown file containing: session-to-message maps, all human messages verbatim, rate limit events, longest subagents, and detailed per-session breakdowns.

### Phase 2: Read and Audit

1. Read the working notes file produced by Phase 1b (preferred) or the condensed JSON from Phase 1.
2. Read the style guide: `SKILL_DIR/references/blog-style-guide.md`
3. Read the stats markdown file produced by Phase 1.

**Before writing anything**, audit the extraction:
- Count the total number of sessions. Note this number.
- Note the first session's start_time and the last session's end_time.
- For each session, note the number of turns and subagents. Sessions with many turns need proportionally more coverage.
- **Map every human message to its session.** For each session, list the timestamps of its human messages (non-context-continuation `"user"` turns). This prevents misattributing a quote from session N to session N+1 when they have overlapping themes. Adjacent sessions often continue the same work — the session boundary is a context window artifact, but the messages still belong to specific sessions.
- Identify any large time gaps between sessions.

Report to the user: "The extraction contains N sessions spanning from [FIRST_TIME] to [LAST_TIME], with N subagents total. I will now write a blog post covering all N sessions."

### Phase 3: Write the Blog Post

Your only inputs are the extraction data (working notes or JSON) and the style guide. Do not read any other files — no existing blog posts, no previous output, nothing else.

Write the blog post following the style guide. Key requirements:

- **Every session must appear in the narrative.** Group sessions into logical development phases, but do not let any session disappear. Even a 3-minute session gets at least one sentence or a sub-timeline entry.
- **Every timestamp must come from the extraction data.** Every phase heading, every sub-timeline entry, every event reference. Do not use vague time references ("later that evening", "around midnight") when the data has specific timestamps.
- **Every developer quote must be verbatim.** Copy the exact text from the `"user"` field in the JSON. Do not shorten, paraphrase, or clean up their words. Preserve typos, capitalization, and phrasing exactly as they appear.
- **Do NOT write a "By the Numbers" section.** The stats block is pre-generated and will be appended mechanically later. End the blog after the "Reflections" section.
- Follow all other rules in the style guide (tone, structure, phase headings with durations, sub-timelines, gap handling, rate limit coverage, etc.)

Write to: `./output/<project>-<descriptive-slug>.md`

### Phase 4: Review Against Extraction

Read the blog post you just wrote. Then re-read the extraction data. Run through each check below and fix any failures by editing the blog post directly.

#### Check 1: Session Coverage
For every session in the extraction, confirm it appears somewhere in the blog. Check by scanning for timestamps or session details that match each session's time range. If any session is missing, add it — even a single sentence is enough for a minor session.

#### Check 2: Gap Markers vs. Actual Activity
For every `> *~N hours with no messages.*` gap marker in the blog, verify it's real: check the extraction for sessions or turns that fall within that gap's time range. If there were actually messages or active sessions during a "gap", remove the gap marker and narrate the activity instead. This has been a recurring error — the writer inserts gap markers where there were actually developer messages.

#### Check 3: Proportional Detail
Identify the 3 sessions with the most turns and subagents in the extraction. Check that these sessions get the most detailed coverage in the blog (multiple paragraphs, sub-timelines, specific errors and fixes). If a high-activity session is covered in only 1-2 sentences, expand it. Dense debugging sessions with many turns especially need sub-timelines (`**HH:MM -- description.**`).

#### Check 4: Verbatim Quote Check (ALL quotes)
For **every** blockquoted developer message (`> ...`) in the blog, find the matching `"user"` field in the extraction data. Verify they match character-for-character. If any quote has been altered (even slightly — added punctuation, changed wording, removed a typo), fix it. If any blockquoted text does not appear in the extraction at all, it is a **fabricated quote** — delete it immediately and replace with prose description. This is a hard rule: if you cannot find the exact text in the extraction data, it must not appear in blockquotes.

#### Check 5: Rate Limit Coverage (with date verification)
Count the rate limit events in the extraction (look for subagent outcomes containing "hit your limit" or "resets" or agents with very short durations and zero output). Note the **full date and time** of each event, not just the HH:MM. Verify each one appears in the blog with: the correct date, the timestamp it happened, what was interrupted, and how work resumed. **Watch for date confusion:** two events can share the same HH:MM but occur on different days. A rate limit from Monday at 13:08 must not be placed in a Tuesday section, even if both have activity at 13:08.

#### Check 6: Timestamps on Headings
Verify every `###` heading has a timestamp and a duration. If any heading is missing either, add them from the extraction data.

#### Check 7: Phase Duration vs. Session Duration
For any phase that spans a long session (especially overnight or multi-hour sessions), verify the phase duration reflects actual activity, not session idle time. Check subagent `duration_seconds` values — if the longest subagent took 10 minutes but the next developer message came hours later, the phase duration should reflect the agent work time (~10 minutes or the total wave time), NOT the gap to the next message. Insert a gap marker between agent completion and the next developer message.

#### Check 8: Day-of-Week Accuracy
If any day names appear in the blog (Sunday, Monday, Tuesday, etc.), verify them against the actual dates. February has predictable day mappings — compute from the date, don't guess. An incorrect day of the week is a factual error.

#### Check 9: Chronological Order Within Sections
Scan every `###` section for sub-timeline entries (`**HH:MM -- ...**`) and other timestamped references. Verify they appear in strictly increasing chronological order. If an event at 20:44 appears after a heading or sub-timeline entry at 20:59, it is in the wrong section — move it to an earlier section where it belongs, or reorder. Also verify that no event timestamp is *before* its section's heading timestamp.

After completing all checks and making any needed edits, note what you fixed.

### Phase 5: Append Stats

1. Read the stats markdown file from Phase 1.
2. Append its contents to the end of the blog post file, after the Reflections section.

This keeps the "By the Numbers" section accurate — the numbers come directly from the extraction script, not from the LLM.

### Phase 6: Report

Tell the user:
- Where the blog post was written
- Word count
- How many sessions were covered vs. total in the extraction
- The time range covered
- What the review step found and fixed (if anything)
