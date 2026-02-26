# claude-skills

A collection of Claude Code skills for development workflows.

## Install

```
/plugin marketplace add https://github.com/JackDallas/claude-skills
/plugin install claude-skills
```

Or clone and install locally:

```bash
git clone https://github.com/JackDallas/claude-skills.git
# Then in Claude Code:
# /plugin install --path /path/to/claude-skills
```

## Skills

### session-blog

Generate documentary-style blog posts from Claude Code session logs.

```
/session-blog <project> <from-date> <to-date>
```

Example: `/session-blog voxelbox 2026-02-22 2026-02-24`

Extracts session history for a project and date range, then writes a narrative markdown post documenting the human-AI collaboration — what the developer asked for, how the orchestrator broke it down, what subagents built, and what went wrong along the way.

**Pipeline:**

1. **Extract** — Stream JSONL session logs from `~/.claude/projects/`, filter ~97% noise, produce condensed JSON + working notes
2. **Audit** — Count sessions, map human messages to sessions, identify gaps
3. **Write** — Generate a 3000-4500 word blog post following the style guide
4. **Review** — Run 9 automated checks (session coverage, verbatim quotes, chronological ordering, rate limit coverage, etc.) and fix any issues
5. **Append stats** — Mechanically add a "By the Numbers" section from extraction data

Output goes to `./output/<project>-<slug>.md` in your current working directory.

**What it produces:**

A third-person documentary narrative that clearly attributes actions between the human developer and AI agents, uses verbatim developer quotes (typos and all), timestamps everything from the session data, and documents errors, rate limits, debugging marathons, and human corrections.

**Requirements:** Python 3.9+ (stdlib only), Claude Code with session logs in `~/.claude/projects/`

[Full details](skills/session-blog/SKILL.md)

## Project structure

```
.claude-plugin/
  plugin.json                      # Plugin manifest
skills/
  session-blog/
    SKILL.md                       # Skill definition and 6-phase pipeline
    scripts/
      extract.py                   # JSONL -> condensed JSON + stats
      build_working_notes.py       # JSON -> structured working notes
    references/
      blog-style-guide.md          # Writing guidelines
```

## License

MIT
