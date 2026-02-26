#!/usr/bin/env python3
"""Extract condensed session data from Claude Code JSONL logs.

Streams JSONL files line-by-line, filters noise (~97% reduction),
and produces a structured JSON summary suitable for blog post generation.

Usage:
    python3 extract.py --project voxelbox --from 2026-02-22 --to 2026-02-23 --output extractions/
"""

import argparse
import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Optional, Set


def find_project_dir(project_name: str) -> Path:
    """Resolve project name to Claude Code project directory."""
    claude_projects = Path.home() / ".claude" / "projects"
    if not claude_projects.exists():
        sys.exit(f"Error: {claude_projects} does not exist")

    # Scan for directory ending with -{project_name}
    suffix = f"-{project_name}"
    candidates = [d for d in claude_projects.iterdir() if d.is_dir() and d.name.endswith(suffix)]

    if not candidates:
        # Also try exact match
        candidates = [d for d in claude_projects.iterdir() if d.is_dir() and d.name == project_name]

    if not candidates:
        available = [d.name for d in claude_projects.iterdir() if d.is_dir()]
        sys.exit(f"Error: No project matching '{project_name}'. Available: {available}")

    if len(candidates) > 1:
        print(f"Warning: Multiple matches for '{project_name}': {[c.name for c in candidates]}", file=sys.stderr)
        # Pick the one with the most files (likely the active one)
        candidates.sort(key=lambda d: len(list(d.glob("*.jsonl"))), reverse=True)

    return candidates[0]


def parse_timestamp(ts_str: str) -> datetime:
    """Parse ISO timestamp string to datetime."""
    # Handle both Z and +00:00 formats
    if ts_str.endswith("Z"):
        ts_str = ts_str[:-1] + "+00:00"
    return datetime.fromisoformat(ts_str)


def get_session_start_time(jsonl_path: Path) -> Optional[datetime]:
    """Get the first timestamp from a JSONL file without loading it all."""
    with open(jsonl_path) as f:
        for line in f:
            try:
                d = json.loads(line)
                ts = d.get("timestamp")
                if ts:
                    return parse_timestamp(ts)
            except (json.JSONDecodeError, ValueError):
                continue
    return None


def find_session_files(project_dir: Path, date_from: datetime, date_to: datetime) -> List[Path]:
    """Find JSONL session files within the date range."""
    # date_to is inclusive, so we check up to end of that day
    date_to_end = date_to + timedelta(days=1)

    sessions = []
    for jsonl_path in sorted(project_dir.glob("*.jsonl")):
        start = get_session_start_time(jsonl_path)
        if start and date_from <= start < date_to_end:
            sessions.append(jsonl_path)

    return sessions


def truncate(s: str, max_len: int) -> str:
    """Truncate string to max_len, adding ellipsis if needed."""
    if len(s) <= max_len:
        return s
    return s[:max_len - 3] + "..."


def summarize_tool_use(block: dict) -> Optional[dict]:
    """Summarize a tool_use block to its essential info."""
    tool = block.get("name", "unknown")
    inp = block.get("input", {})

    if tool in ("Write", "Edit", "Read"):
        target = inp.get("file_path", "")
    elif tool == "Bash":
        target = truncate(inp.get("command", ""), 150)
    elif tool in ("Glob", "Grep"):
        target = inp.get("pattern", "")
    elif tool == "Task":
        target = inp.get("description", inp.get("prompt", ""))
        target = truncate(target, 150)
    else:
        # For other tools, try common fields
        target = inp.get("file_path", inp.get("command", inp.get("pattern", "")))
        if isinstance(target, str):
            target = truncate(target, 150)
        else:
            target = ""

    return {"tool": tool, "target": target}


def accumulate_usage(totals: dict, usage: dict) -> None:
    """Add usage fields from an assistant message to running totals."""
    totals["input_tokens"] += usage.get("input_tokens", 0)
    totals["output_tokens"] += usage.get("output_tokens", 0)
    totals["cache_creation_input_tokens"] += usage.get("cache_creation_input_tokens", 0)
    totals["cache_read_input_tokens"] += usage.get("cache_read_input_tokens", 0)


def new_usage_totals() -> dict:
    """Create a fresh usage totals dict."""
    return {
        "input_tokens": 0,
        "output_tokens": 0,
        "cache_creation_input_tokens": 0,
        "cache_read_input_tokens": 0,
    }


def calculate_cost(usage: dict, model: str = "claude-opus-4-6") -> dict:
    """Calculate retail API cost from token usage.

    Pricing per million tokens (as of Feb 2026):
      claude-opus-4-6:  $15 input, $75 output, $18.75 cache write, $1.50 cache read
      claude-sonnet-4-6: $3 input, $15 output, $3.75 cache write, $0.30 cache read
    """
    if "opus" in model:
        rates = {
            "input": 15.0,
            "output": 75.0,
            "cache_write": 18.75,
            "cache_read": 1.50,
        }
    elif "sonnet" in model:
        rates = {
            "input": 3.0,
            "output": 15.0,
            "cache_write": 3.75,
            "cache_read": 0.30,
        }
    else:
        # Default to opus pricing
        rates = {
            "input": 15.0,
            "output": 75.0,
            "cache_write": 18.75,
            "cache_read": 1.50,
        }

    input_cost = usage["input_tokens"] / 1_000_000 * rates["input"]
    output_cost = usage["output_tokens"] / 1_000_000 * rates["output"]
    cache_write_cost = usage["cache_creation_input_tokens"] / 1_000_000 * rates["cache_write"]
    cache_read_cost = usage["cache_read_input_tokens"] / 1_000_000 * rates["cache_read"]
    total = input_cost + output_cost + cache_write_cost + cache_read_cost

    return {
        "model": model,
        "input": round(input_cost, 2),
        "output": round(output_cost, 2),
        "cache_write": round(cache_write_cost, 2),
        "cache_read": round(cache_read_cost, 2),
        "total": round(total, 2),
    }


def extract_subagent(jsonl_path: Path) -> dict:
    """Extract summary from a subagent JSONL file in a single pass."""
    agent_id = jsonl_path.stem.replace("agent-", "")
    task_prompt = ""
    tool_counts = {}  # type: Dict[str, int]
    files_modified = []  # type: List[str]
    last_assistant_text = ""
    first_ts = None
    last_ts = None
    error_count = 0
    usage_totals = new_usage_totals()
    last_usage_id = None  # Track to deduplicate per-block usage

    with open(jsonl_path) as f:
        for line in f:
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                continue

            # Track timestamps
            ts_str = d.get("timestamp")
            if ts_str:
                try:
                    ts = parse_timestamp(ts_str)
                    if first_ts is None:
                        first_ts = ts
                    last_ts = ts
                except ValueError:
                    pass

            msg_type = d.get("type", "")

            if msg_type == "user":
                last_usage_id = None  # Reset dedup on new user message
                content = d.get("message", {}).get("content", "")
                if isinstance(content, str) and not task_prompt:
                    task_prompt = truncate(content, 500)
                elif isinstance(content, list):
                    for item in content:
                        if isinstance(item, dict) and item.get("type") == "tool_result":
                            if item.get("is_error"):
                                error_count += 1

            elif msg_type == "assistant":
                msg = d.get("message", {})
                usage = msg.get("usage")
                if usage:
                    # Deduplicate: Claude Code logs each content block
                    # as a separate assistant message with identical usage.
                    # Reset happens on user messages (which separate API calls).
                    uid = (usage.get("input_tokens"), usage.get("output_tokens"),
                           usage.get("cache_creation_input_tokens"),
                           usage.get("cache_read_input_tokens"))
                    if uid != last_usage_id:
                        accumulate_usage(usage_totals, usage)
                        last_usage_id = uid

                msg_content = msg.get("content", [])
                if isinstance(msg_content, list):
                    for block in msg_content:
                        if not isinstance(block, dict):
                            continue
                        if block.get("type") == "text":
                            text = block.get("text", "")
                            if text.strip():
                                last_assistant_text = text
                        elif block.get("type") == "tool_use":
                            tool_name = block.get("name", "unknown")
                            tool_counts[tool_name] = tool_counts.get(tool_name, 0) + 1
                            if tool_name in ("Write", "Edit"):
                                fp = block.get("input", {}).get("file_path", "")
                                if fp and fp not in files_modified:
                                    files_modified.append(fp)

    duration = None
    if first_ts and last_ts:
        duration = int((last_ts - first_ts).total_seconds())

    # Shorten file paths to last 2 components
    short_files = []
    for fp in files_modified[:8]:
        parts = fp.rstrip("/").split("/")
        short_files.append("/".join(parts[-2:]) if len(parts) > 2 else fp)

    return {
        "agent_id": agent_id,
        "task": truncate(task_prompt, 150),
        "tools": tool_counts,
        "files_modified": short_files,
        "outcome": truncate(last_assistant_text, 150),
        "duration_seconds": duration,
        "error_count": error_count,
        "usage": usage_totals,
    }


def process_session(jsonl_path: Path, project_dir: Path) -> dict:
    """Process a single session JSONL file."""
    session_id = jsonl_path.stem
    slug = ""
    model = ""
    start_time = None
    end_time = None

    turns = []  # type: List[dict]
    current_turn = None  # type: Optional[dict]

    all_files_created = []  # type: List[str]
    all_files_modified = []  # type: List[str]
    usage_totals = new_usage_totals()
    last_usage_id = None  # Track to deduplicate per-block usage

    with open(jsonl_path) as f:
        for line in f:
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                continue

            msg_type = d.get("type", "")

            # Track timestamps
            ts_str = d.get("timestamp")
            if ts_str:
                try:
                    ts = parse_timestamp(ts_str)
                    if start_time is None:
                        start_time = ts
                    end_time = ts
                except ValueError:
                    pass

            # Skip noise
            if msg_type == "progress":
                continue
            if msg_type == "file-history-snapshot":
                continue

            # Extract metadata
            if not slug and d.get("slug"):
                slug = d["slug"]

            if msg_type == "system":
                # Keep minimal system info - don't create turns for these
                continue

            if msg_type == "queue-operation":
                # Attach to current turn if exists
                if current_turn is not None:
                    content = d.get("content", "")
                    try:
                        qdata = json.loads(content)
                        op = d.get("operation", "")
                        desc = qdata.get("description", "")
                        if op == "enqueue" and desc:
                            current_turn.setdefault("subagents_launched", []).append(desc)
                    except (json.JSONDecodeError, TypeError):
                        pass
                continue

            if msg_type == "user":
                last_usage_id = None  # Reset dedup on new user message
                msg = d.get("message", {})
                content = msg.get("content", "")

                # User message with string content (human or task-notification)
                if isinstance(content, str):
                    if "<task-notification>" in content:
                        # Task notification - attach to current turn
                        if current_turn is not None:
                            # Extract task info
                            task_id_m = re.search(r"<task-id>(.*?)</task-id>", content)
                            status_m = re.search(r"<status>(.*?)</status>", content)
                            summary_m = re.search(r"<summary>(.*?)</summary>", content)
                            result_m = re.search(r"<result>([\s\S]*?)(?:</result>|$)", content)

                            notification = {
                                "task_id": task_id_m.group(1) if task_id_m else "",
                                "status": status_m.group(1) if status_m else "",
                                "summary": summary_m.group(1) if summary_m else "",
                            }
                            if result_m:
                                notification["result_preview"] = truncate(result_m.group(1).strip(), 300)
                            current_turn.setdefault("task_notifications", []).append(notification)
                        continue
                    else:
                        # Human message - start new turn
                        if current_turn is not None:
                            turns.append(current_turn)

                        # Compact large user messages
                        user_text = content
                        if content.startswith("This session is being continued from a previous conversation"):
                            # Context continuation - just note it, not real human input
                            user_text = "[context continuation from previous session]"
                        elif len(content) > 2000:
                            # Long messages (plans, etc) - keep first 2000 chars
                            user_text = truncate(content, 2000)

                        current_turn = {
                            "timestamp": ts_str or "",
                            "user": user_text,
                            "assistant_texts": [],
                            "tool_calls": [],  # raw accumulator, compacted later
                            "subagents_launched": [],
                            "task_notifications": [],
                            "errors": [],
                        }

                elif isinstance(content, list):
                    # Tool result list - check for errors
                    for item in content:
                        if isinstance(item, dict) and item.get("type") == "tool_result":
                            if item.get("is_error"):
                                error_text = ""
                                item_content = item.get("content", "")
                                if isinstance(item_content, str):
                                    error_text = truncate(item_content, 200)
                                elif isinstance(item_content, list):
                                    for sub in item_content:
                                        if isinstance(sub, dict) and sub.get("type") == "text":
                                            error_text = truncate(sub.get("text", ""), 200)
                                            break
                                if current_turn is not None:
                                    current_turn["errors"].append(error_text)

            elif msg_type == "assistant":
                msg = d.get("message", {})
                usage = msg.get("usage")
                if usage:
                    # Deduplicate: Claude Code logs each content block
                    # as a separate assistant message with identical usage.
                    # Reset happens on user messages (which separate API calls).
                    uid = (usage.get("input_tokens"), usage.get("output_tokens"),
                           usage.get("cache_creation_input_tokens"),
                           usage.get("cache_read_input_tokens"))
                    if uid != last_usage_id:
                        accumulate_usage(usage_totals, usage)
                        last_usage_id = uid

                msg_content = msg.get("content", [])

                # Extract model info
                if not model and msg.get("model"):
                    model = msg["model"]

                if isinstance(msg_content, list):
                    for block in msg_content:
                        if not isinstance(block, dict):
                            continue

                        if block.get("type") == "thinking":
                            # Skip thinking blocks
                            continue
                        elif block.get("type") == "text":
                            text = block.get("text", "").strip()
                            if text and current_turn is not None:
                                current_turn["assistant_texts"].append(text)
                        elif block.get("type") == "tool_use":
                            if current_turn is not None:
                                tool_name = block.get("name", "unknown")
                                summary = summarize_tool_use(block)
                                current_turn["tool_calls"].append(summary)
                                # Track file operations
                                fp = block.get("input", {}).get("file_path", "")
                                if fp:
                                    if tool_name == "Write" and fp not in all_files_created:
                                        all_files_created.append(fp)
                                    elif tool_name == "Edit" and fp not in all_files_modified:
                                        all_files_modified.append(fp)

    # Don't forget the last turn
    if current_turn is not None:
        turns.append(current_turn)

    # Compact turns for output
    for turn in turns:
        # Aggregate tool calls by tool name
        tool_agg = {}  # type: Dict[str, dict]
        for tc in turn.pop("tool_calls", []):
            name = tc["tool"]
            if name not in tool_agg:
                tool_agg[name] = {"count": 0, "targets": []}
            tool_agg[name]["count"] += 1
            target = tc.get("target", "")
            if target and len(tool_agg[name]["targets"]) < 3:
                # Shorten file paths to just the last 2 components
                if "/" in target and not target.startswith("-"):
                    parts = target.rstrip("/").split("/")
                    target = "/".join(parts[-2:]) if len(parts) > 2 else target
                tool_agg[name]["targets"].append(truncate(target, 80))
        if tool_agg:
            turn["tools"] = {k: {"count": v["count"], "targets": v["targets"]}
                             for k, v in tool_agg.items()}

        # Keep only first assistant text (truncated), plus count of others
        texts = turn.get("assistant_texts", [])
        if texts:
            turn["assistant_text"] = truncate(texts[0], 200)
            if len(texts) > 1:
                turn["assistant_text_count"] = len(texts)
        turn.pop("assistant_texts", None)

        # Compact task notifications - just keep summary strings
        notifs = turn.get("task_notifications", [])
        if notifs:
            turn["task_notifications"] = [
                n.get("summary", n.get("status", "")) for n in notifs
            ]

        # Clean up empty lists
        if not turn.get("subagents_launched"):
            turn.pop("subagents_launched", None)
        if not turn.get("task_notifications"):
            turn.pop("task_notifications", None)
        if not turn.get("errors"):
            turn.pop("errors", None)
        if not turn.get("tools"):
            turn.pop("tools", None)

    # Process subagents
    subagent_summaries = []
    subagent_dir = project_dir / session_id / "subagents"
    if subagent_dir.exists():
        for agent_file in sorted(subagent_dir.glob("agent-*.jsonl")):
            summary = extract_subagent(agent_file)
            subagent_summaries.append(summary)
            # Merge file tracking
            for fp in summary.get("files_modified", []):
                if fp not in all_files_modified:
                    all_files_modified.append(fp)
            # Accumulate subagent usage into session totals
            if summary.get("usage"):
                accumulate_usage(usage_totals, summary["usage"])

    return {
        "session_id": session_id,
        "slug": slug,
        "start_time": start_time.isoformat() if start_time else "",
        "end_time": end_time.isoformat() if end_time else "",
        "model": model,
        "turns": turns,
        "subagent_summaries": subagent_summaries,
        "files_created": all_files_created,
        "files_modified": all_files_modified,
        "usage": usage_totals,
    }


def strip_common_prefix(paths: List[str]) -> List[str]:
    """Strip common path prefix for readability."""
    if not paths:
        return paths
    parts = [p.split("/") for p in paths]
    prefix_len = 0
    for components in zip(*parts):
        if len(set(components)) == 1:
            prefix_len += 1
        else:
            break
    if prefix_len > 0:
        return ["/".join(p.split("/")[prefix_len:]) for p in paths]
    return paths


def main():
    parser = argparse.ArgumentParser(description="Extract Claude Code session logs to condensed JSON")
    parser.add_argument("--project", required=True, help="Project name (e.g., voxelbox)")
    parser.add_argument("--from", dest="date_from", required=True, help="Start date (YYYY-MM-DD)")
    parser.add_argument("--to", dest="date_to", required=True, help="End date inclusive (YYYY-MM-DD)")
    parser.add_argument("--output", default="extractions/", help="Output directory")
    args = parser.parse_args()

    # Parse dates
    date_from = datetime.strptime(args.date_from, "%Y-%m-%d").replace(tzinfo=timezone.utc)
    date_to = datetime.strptime(args.date_to, "%Y-%m-%d").replace(tzinfo=timezone.utc)

    print(f"Project: {args.project}", file=sys.stderr)
    print(f"Date range: {args.date_from} to {args.date_to}", file=sys.stderr)

    # Find project directory
    project_dir = find_project_dir(args.project)
    print(f"Project dir: {project_dir}", file=sys.stderr)

    # Find session files
    session_files = find_session_files(project_dir, date_from, date_to)
    print(f"Found {len(session_files)} session files", file=sys.stderr)

    if not session_files:
        sys.exit("No session files found in date range")

    # Process each session
    sessions = []
    total_subagents = 0
    total_human_messages = 0
    all_files_touched = set()
    global_usage = new_usage_totals()

    for sf in session_files:
        print(f"Processing {sf.name} ({sf.stat().st_size / 1024 / 1024:.1f} MB)...", file=sys.stderr)
        session = process_session(sf, project_dir)
        sessions.append(session)

        total_subagents += len(session.get("subagent_summaries", []))
        total_human_messages += len([t for t in session.get("turns", []) if t.get("user")])
        all_files_touched.update(session.get("files_created", []))
        all_files_touched.update(session.get("files_modified", []))
        if session.get("usage"):
            accumulate_usage(global_usage, session["usage"])

    # Sort by start time
    sessions.sort(key=lambda s: s.get("start_time", ""))

    # Strip common prefix from file paths across all sessions
    all_paths = list(all_files_touched)
    if all_paths:
        # Find the common prefix
        parts = [p.split("/") for p in all_paths if p]
        if parts:
            prefix_len = 0
            for components in zip(*parts):
                if len(set(components)) == 1:
                    prefix_len += 1
                else:
                    break
            if prefix_len > 0:
                prefix = "/".join(parts[0][:prefix_len])
                # Apply to all sessions
                for session in sessions:
                    session["files_created"] = [p.replace(prefix + "/", "") for p in session.get("files_created", [])]
                    session["files_modified"] = [p.replace(prefix + "/", "") for p in session.get("files_modified", [])]
                    for sa in session.get("subagent_summaries", []):
                        sa["files_modified"] = [p.replace(prefix + "/", "") for p in sa.get("files_modified", [])]

    # Determine the dominant model across sessions
    model_used = "claude-opus-4-6"
    for s in sessions:
        if s.get("model"):
            model_used = s["model"]
            break

    cost = calculate_cost(global_usage, model_used)

    output = {
        "project": args.project,
        "date_range": f"{args.date_from} to {args.date_to}",
        "sessions": sessions,
        "stats": {
            "total_sessions": len(sessions),
            "total_subagents": total_subagents,
            "total_human_messages": total_human_messages,
            "total_files_touched": len(all_files_touched),
            "usage": global_usage,
            "cost": cost,
        },
    }

    # Write output
    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)
    output_file = output_dir / f"{args.project}-{args.date_from}-to-{args.date_to}.json"

    with open(output_file, "w") as f:
        json.dump(output, f, indent=2, default=str)

    size_kb = output_file.stat().st_size / 1024
    print(f"\nOutput: {output_file} ({size_kb:.1f} KB)", file=sys.stderr)
    print(f"Sessions: {len(sessions)}", file=sys.stderr)
    print(f"Subagents: {total_subagents}", file=sys.stderr)
    print(f"Human messages: {total_human_messages}", file=sys.stderr)
    print(f"Files touched: {len(all_files_touched)}", file=sys.stderr)
    print(f"\nToken usage:", file=sys.stderr)
    print(f"  Input:       {global_usage['input_tokens']:>12,}", file=sys.stderr)
    print(f"  Output:      {global_usage['output_tokens']:>12,}", file=sys.stderr)
    print(f"  Cache write: {global_usage['cache_creation_input_tokens']:>12,}", file=sys.stderr)
    print(f"  Cache read:  {global_usage['cache_read_input_tokens']:>12,}", file=sys.stderr)
    print(f"\nEstimated cost ({model_used}):", file=sys.stderr)
    print(f"  Input:       ${cost['input']:>8.2f}", file=sys.stderr)
    print(f"  Output:      ${cost['output']:>8.2f}", file=sys.stderr)
    print(f"  Cache write: ${cost['cache_write']:>8.2f}", file=sys.stderr)
    print(f"  Cache read:  ${cost['cache_read']:>8.2f}", file=sys.stderr)
    print(f"  Total:       ${cost['total']:>8.2f}", file=sys.stderr)

    # Generate the "By the Numbers" stats block as pre-formatted markdown
    # This is mechanical — no LLM involvement, just data formatting
    first_ts = sessions[0].get("start_time", "")[:16] if sessions else "?"
    last_ts = sessions[-1].get("end_time", "")[:16] if sessions else "?"

    # Calculate wall-clock span
    wall_clock_str = ""
    if sessions and sessions[0].get("start_time") and sessions[-1].get("end_time"):
        try:
            t0 = parse_timestamp(sessions[0]["start_time"])
            t1 = parse_timestamp(sessions[-1]["end_time"])
            hours = (t1 - t0).total_seconds() / 3600
            wall_clock_str = f"~{hours:.0f} hours"
        except (ValueError, TypeError):
            pass

    def fmt_tokens(n: int) -> str:
        """Format token count with K/M suffix."""
        if n >= 1_000_000:
            return f"{n / 1_000_000:.1f}M"
        elif n >= 1_000:
            return f"{n / 1_000:.0f}K"
        return str(n)

    stats_md = f"""## By the Numbers

- **Wall-clock span:** {wall_clock_str} ({first_ts} to {last_ts} UTC)
- **Sessions:** {len(sessions)} | **Subagents spawned:** {total_subagents} | **Files touched:** {len(all_files_touched)}
- **Human messages:** {total_human_messages}
- **Model:** {model_used}
- **Token usage:** {fmt_tokens(global_usage['input_tokens'])} input | {fmt_tokens(global_usage['output_tokens'])} output | {fmt_tokens(global_usage['cache_creation_input_tokens'])} cache write | {fmt_tokens(global_usage['cache_read_input_tokens'])} cache read
"""

    stats_file = output_dir / f"{args.project}-{args.date_from}-to-{args.date_to}-stats.md"
    with open(stats_file, "w") as f:
        f.write(stats_md)

    # Print output paths to stdout (JSON first, stats second)
    print(str(output_file))
    print(str(stats_file))


if __name__ == "__main__":
    main()
