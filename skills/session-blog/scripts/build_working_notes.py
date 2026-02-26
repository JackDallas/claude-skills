#!/usr/bin/env python3
"""
Build comprehensive working notes from a session extraction JSON.
Produces a markdown file that a blog writer can use as their sole reference.

Usage:
    python3 build_working_notes.py <input.json> <output.md>
"""

import json
import sys
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime


def load_data(path: str) -> Dict[str, Any]:
    with open(path, "r") as f:
        return json.load(f)


def fmt_ts(ts_str: str) -> str:
    """Format an ISO timestamp to a readable string."""
    if not ts_str:
        return "(no timestamp)"
    # Handle both +00:00 and Z suffixes
    ts = ts_str.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(ts)
        return dt.strftime("%Y-%m-%d %H:%M:%S UTC")
    except Exception:
        return ts_str


def short_ts(ts_str: str) -> str:
    """Format to just HH:MM."""
    if not ts_str:
        return "??:??"
    ts = ts_str.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(ts)
        return dt.strftime("%H:%M")
    except Exception:
        return ts_str


def truncate(text: str, max_len: int) -> str:
    if not text:
        return "(empty)"
    if len(text) <= max_len:
        return text
    return text[:max_len] + "..."


def is_context_continuation(user_text: str) -> bool:
    """Check if this is a context continuation message (auto-generated blob)."""
    if not user_text:
        return True
    stripped = user_text.strip().lower()
    markers = [
        "[context_continuation]",
        "[context continuation",
        "[context continuation from previous session]",
    ]
    for m in markers:
        if stripped.startswith(m):
            return True
    return False


def is_task_notification_only(turn: Dict[str, Any]) -> bool:
    """Check if a turn only has task notifications and no real user message."""
    user = turn.get("user", "")
    if not user:
        return True
    # If the user field starts with <task-notification> it's not a real human message
    if isinstance(user, str) and user.strip().startswith("<task-notification>"):
        return True
    return False


def collect_rate_limit_events(data: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Find all rate limit events across all sessions."""
    events = []
    for session in data["sessions"]:
        sid = session["session_id"]
        slug = session.get("slug", "")
        # Check turn errors
        for turn in session.get("turns", []):
            for err in turn.get("errors", []):
                if "hit your limit" in err.lower() or "rate limit" in err.lower() or "resets" in err.lower():
                    events.append({
                        "session_id": sid,
                        "session_slug": slug,
                        "timestamp": turn.get("timestamp", ""),
                        "source": "turn_error",
                        "text": err,
                        "type": "turn"
                    })
        # Check subagent outcomes
        for sa in session.get("subagent_summaries", []):
            outcome = sa.get("outcome", "")
            task = sa.get("task", "")
            if any(kw in outcome.lower() for kw in ["hit your limit", "rate limit", "resets"]):
                events.append({
                    "session_id": sid,
                    "session_slug": slug,
                    "agent_id": sa.get("agent_id", ""),
                    "task": task[:200],
                    "outcome": outcome[:300],
                    "duration_seconds": sa.get("duration_seconds", 0),
                    "source": "subagent_outcome",
                    "type": "subagent"
                })
            if any(kw in task.lower() for kw in ["hit rate limit", "rate limit"]):
                events.append({
                    "session_id": sid,
                    "session_slug": slug,
                    "agent_id": sa.get("agent_id", ""),
                    "task": task[:200],
                    "outcome": outcome[:300],
                    "duration_seconds": sa.get("duration_seconds", 0),
                    "source": "subagent_task_mentions_rate_limit",
                    "type": "subagent"
                })
    return events


def get_longest_subagents(data: Dict[str, Any], n: int = 5) -> List[Dict[str, Any]]:
    """Find the N longest-running subagents."""
    all_agents = []
    for session in data["sessions"]:
        sid = session["session_id"]
        slug = session.get("slug", "")
        for sa in session.get("subagent_summaries", []):
            all_agents.append({
                "session_id": sid,
                "session_slug": slug,
                "agent_id": sa.get("agent_id", ""),
                "task": sa.get("task", "")[:200],
                "outcome": sa.get("outcome", "")[:200],
                "duration_seconds": sa.get("duration_seconds", 0),
                "error_count": sa.get("error_count", 0),
                "tools": sa.get("tools", {}),
                "files_modified": sa.get("files_modified", [])
            })
    all_agents.sort(key=lambda x: x["duration_seconds"], reverse=True)
    return all_agents[:n]


def build_working_notes(data: Dict[str, Any], input_path: str) -> str:
    lines = []  # type: List[str]

    def w(text: str = ""):
        lines.append(text)

    sessions = data["sessions"]
    total_sessions = len(sessions)
    total_turns = sum(len(s.get("turns", [])) for s in sessions)
    total_subagents = sum(len(s.get("subagent_summaries", [])) for s in sessions)

    # Collect all human messages across all sessions
    all_human_msgs = []  # type: List[Dict[str, Any]]
    session_human_map = {}  # type: Dict[str, List[Dict[str, Any]]]

    for session in sessions:
        sid = session["session_id"]
        slug = session.get("slug", "")
        session_msgs = []
        for turn in session.get("turns", []):
            user_text = turn.get("user", "")
            if not user_text:
                continue
            if is_context_continuation(user_text):
                continue
            if is_task_notification_only(turn):
                continue
            msg = {
                "session_id": sid,
                "session_slug": slug,
                "timestamp": turn.get("timestamp", ""),
                "text": user_text,
                "text_truncated": truncate(user_text, 500),
            }
            all_human_msgs.append(msg)
            session_msgs.append(msg)
        session_human_map[sid] = session_msgs

    # ========================
    # HEADER
    # ========================
    project = data.get("project", "unknown")
    w(f"# {project} Session Working Notes")
    w()
    w(f"**Extraction:** `{input_path}`")
    w(f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    w(f"**Date range:** {data.get('date_range', 'unknown')}")
    w()

    # ========================
    # TOTAL STATS
    # ========================
    w("## Total Stats")
    w()
    w(f"- **Sessions:** {total_sessions}")
    w(f"- **Total turns:** {total_turns}")
    w(f"- **Total subagents:** {total_subagents}")
    w(f"- **Total human messages (non-continuation):** {len(all_human_msgs)}")
    if sessions:
        w(f"- **First session start:** {fmt_ts(sessions[0].get('start_time', ''))}")
        w(f"- **Last session end:** {fmt_ts(sessions[-1].get('end_time', ''))}")
    w()

    # ========================
    # SESSION-TO-HUMAN-MESSAGE MAP
    # ========================
    w("## Session-to-Human-Message Map")
    w()
    w("This is critical for attribution. Each message belongs to exactly one session.")
    w()
    for session in sessions:
        sid = session["session_id"]
        slug = session.get("slug", "")
        msgs = session_human_map.get(sid, [])
        w(f"### Session `{slug}` ({sid[:12]}...)")
        w(f"- Time: {fmt_ts(session.get('start_time', ''))} to {fmt_ts(session.get('end_time', ''))}")
        w(f"- Human messages: {len(msgs)}")
        for i, msg in enumerate(msgs):
            w(f"  - [{i+1}] {fmt_ts(msg['timestamp'])}: `{truncate(msg['text'], 80)}`")
        w()

    # ========================
    # RATE LIMIT EVENTS
    # ========================
    w("## Rate Limit Events")
    w()
    rate_events = collect_rate_limit_events(data)
    if not rate_events:
        w("No rate limit events found in the extraction.")
    else:
        w(f"**Total rate limit events found:** {len(rate_events)}")
        w()
        for i, evt in enumerate(rate_events):
            w(f"### Rate Limit Event {i+1}")
            w(f"- **Session:** `{evt.get('session_slug', '')}` ({evt.get('session_id', '')[:12]}...)")
            if evt.get("timestamp"):
                w(f"- **Timestamp:** {fmt_ts(evt['timestamp'])}")
            w(f"- **Source:** {evt.get('source', '')}")
            if evt.get("agent_id"):
                w(f"- **Agent ID:** {evt['agent_id']}")
            if evt.get("task"):
                w(f"- **Task:** {evt['task']}")
            if evt.get("outcome"):
                w(f"- **Outcome text:** {evt['outcome']}")
            if evt.get("text"):
                w(f"- **Error text:** {evt['text']}")
            if evt.get("duration_seconds"):
                w(f"- **Duration:** {evt['duration_seconds']}s")
            w()
    w()

    # ========================
    # 5 LONGEST-RUNNING SUBAGENTS
    # ========================
    w("## 5 Longest-Running Subagents")
    w()
    longest = get_longest_subagents(data, 5)
    for i, sa in enumerate(longest):
        w(f"### #{i+1}: {sa['duration_seconds']}s")
        w(f"- **Session:** `{sa['session_slug']}` ({sa['session_id'][:12]}...)")
        w(f"- **Agent ID:** {sa['agent_id']}")
        w(f"- **Task:** {sa['task']}")
        w(f"- **Outcome:** {sa['outcome']}")
        w(f"- **Error count:** {sa['error_count']}")
        w(f"- **Tools:** {sa['tools']}")
        w(f"- **Files modified:** {sa['files_modified'][:10]}")
        w()

    # ========================
    # DETAILED PER-SESSION BREAKDOWN
    # ========================
    w("---")
    w()
    w("## Detailed Per-Session Breakdown")
    w()

    for idx, session in enumerate(sessions):
        sid = session["session_id"]
        slug = session.get("slug", "")
        turns = session.get("turns", [])
        subagents = session.get("subagent_summaries", [])

        w(f"## Session {idx+1}/{total_sessions}: `{slug}`")
        w()
        w(f"- **Session ID:** {sid}")
        w(f"- **Start:** {fmt_ts(session.get('start_time', ''))}")
        w(f"- **End:** {fmt_ts(session.get('end_time', ''))}")
        w(f"- **Model:** {session.get('model', 'unknown')}")
        w(f"- **Turns:** {len(turns)}")
        w(f"- **Subagents:** {len(subagents)}")
        w()

        # Tool usage across all turns
        tool_totals = {}  # type: Dict[str, int]
        for turn in turns:
            for tool_name, tool_info in turn.get("tools", {}).items():
                if isinstance(tool_info, dict):
                    tool_totals[tool_name] = tool_totals.get(tool_name, 0) + tool_info.get("count", 0)
                else:
                    tool_totals[tool_name] = tool_totals.get(tool_name, 0) + int(tool_info)
        if tool_totals:
            sorted_tools = sorted(tool_totals.items(), key=lambda x: x[1], reverse=True)
            tool_str = ", ".join(f"{name}({count})" for name, count in sorted_tools[:8])
            w(f"**Tool usage (orchestrator):** {tool_str}")
            w()

        # Per-turn details
        w("### Turns")
        w()
        for tidx, turn in enumerate(turns):
            ts = turn.get("timestamp", "")
            user_text = turn.get("user", "")
            is_real_human = bool(user_text) and not is_context_continuation(user_text) and not is_task_notification_only(turn)

            w(f"#### Turn {tidx+1} — {fmt_ts(ts)}")
            w()

            if is_real_human:
                w(f"**HUMAN MESSAGE** (verbatim, first 500 chars):")
                w()
                w("```")
                w(truncate(user_text, 500))
                w("```")
                w()
            elif is_task_notification_only(turn):
                w("*(task notification turn — no human message)*")
                w()
            elif not user_text:
                w("*(no user message)*")
                w()
            else:
                w(f"*(context continuation or auto-generated)*")
                w()

            # Subagents launched
            sa_launched = turn.get("subagents_launched", [])
            if sa_launched:
                w(f"**Subagents launched ({len(sa_launched)}):**")
                for sa_name in sa_launched:
                    w(f"  - {sa_name}")
                w()

            # Task notifications
            task_notifs = turn.get("task_notifications", [])
            if task_notifs:
                w(f"**Task notifications ({len(task_notifs)}):**")
                for tn in task_notifs:
                    w(f"  - {truncate(tn, 150)}")
                w()

            # Errors
            errors = turn.get("errors", [])
            if errors:
                w(f"**Errors ({len(errors)}):**")
                for err in errors:
                    w(f"  - {truncate(err, 300)}")
                w()

            # Tools used this turn
            turn_tools = turn.get("tools", {})
            if turn_tools:
                parts = []
                for tname, tinfo in turn_tools.items():
                    if isinstance(tinfo, dict):
                        cnt = tinfo.get("count", 0)
                        targets = tinfo.get("targets", [])
                        if targets:
                            parts.append(f"{tname}({cnt}, targets: {targets[:3]})")
                        else:
                            parts.append(f"{tname}({cnt})")
                    else:
                        parts.append(f"{tname}({tinfo})")
                w(f"**Tools:** {', '.join(parts)}")
                w()

            # Assistant text snippet
            asst_text = turn.get("assistant_text", "")
            asst_count = turn.get("assistant_text_count", 0)
            if asst_text:
                w(f"**Assistant text** ({asst_count} blocks): {truncate(asst_text, 200)}")
                w()

        # Subagent summaries
        if subagents:
            w(f"### Subagent Summaries ({len(subagents)})")
            w()
            for sa in subagents:
                dur = sa.get("duration_seconds", 0)
                errs = sa.get("error_count", 0)
                w(f"#### Agent `{sa.get('agent_id', '?')[:16]}` — {dur}s, {errs} errors")
                w(f"- **Task:** {truncate(sa.get('task', ''), 200)}")
                w(f"- **Outcome:** {truncate(sa.get('outcome', ''), 200)}")
                w(f"- **Duration:** {dur}s")
                w(f"- **Error count:** {errs}")
                sa_tools = sa.get("tools", {})
                if sa_tools:
                    w(f"- **Tools:** {sa_tools}")
                files_mod = sa.get("files_modified", [])
                if files_mod:
                    w(f"- **Files modified:** {files_mod[:10]}")
                w()

        w("---")
        w()

    return "\n".join(lines)


def main():
    if len(sys.argv) < 3:
        print(f"Usage: {sys.argv[0]} <input.json> <output.md>", file=sys.stderr)
        sys.exit(1)

    input_path = sys.argv[1]
    output_path = sys.argv[2]

    print(f"Loading {input_path}...", file=sys.stderr)
    data = load_data(input_path)
    print(f"Loaded. Sessions: {len(data['sessions'])}", file=sys.stderr)

    notes = build_working_notes(data, input_path)

    with open(output_path, "w") as f:
        f.write(notes)

    # Print summary stats
    sessions = data["sessions"]
    total_human = 0
    for s in sessions:
        for t in s.get("turns", []):
            u = t.get("user", "")
            if u and not is_context_continuation(u) and not is_task_notification_only(t):
                total_human += 1

    size = len(notes.encode("utf-8"))
    print(f"Written to {output_path}", file=sys.stderr)
    print(f"Total sessions: {len(sessions)}", file=sys.stderr)
    print(f"Total human messages: {total_human}", file=sys.stderr)
    print(f"Output size: {size} bytes ({size/1024:.1f} KB)", file=sys.stderr)

    # Print output path to stdout for piping
    print(output_path)


if __name__ == "__main__":
    main()
