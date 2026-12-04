"""Monthly check for AI Dental Radiograph Compare.

1. Reads the MHRA public register (PARD) for dental radiograph AI software and
   compares it with last month's snapshot (free, no AI needed).
2. Asks Claude, with web search, to recheck every tool's facts and look for new
   tools coming onto the UK market.
3. Applies safe, sourced field changes to data/tools.json and writes a report to
   reports/YYYY-MM.md. The GitHub Action then opens a pull request: nothing goes
   live until a person reviews and merges it.
"""
import datetime as dt
import json
import os
import re
import sys
import urllib.request
from pathlib import Path

import anthropic

ROOT = Path(__file__).resolve().parent.parent
TOOLS_FILE = ROOT / "data" / "tools.json"
SNAPSHOT_FILE = ROOT / "data" / "mhra-watch.json"
REPORTS = ROOT / "reports"

MODEL = os.environ.get("CHECK_MODEL", "claude-opus-5-5")
PARD = "https://pard.mhra.gov.uk/searchManufacturersByDevices"
DEVICE_NAMES = ["Dental x-ray image interpretive software"]
CLASSES = ["Class I", "Class IIa", "Class IIb"]

# Fields the agent may change directly. Anything else is reported, not applied.
SAFE_FIELDS = {"uk", "ukNote", "reg", "price", "priceShort", "gbp", "eur", "trial",
               "integ", "pms", "itero", "browser", "data", "news"}


def today():
    return dt.date.today()


def nice_date(d):
    return f"{d.day} {d.strftime('%b %Y')}"


# ---------- 1. MHRA register watch (no AI) ----------
def pard_manufacturers():
    found = {}
    for name in DEVICE_NAMES:
        for cls in CLASSES:
            body = json.dumps({"deviceName": name, "deviceType": cls}).encode()
            req = urllib.request.Request(PARD, data=body, method="POST",
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=60) as r:
                rows = json.load(r) or []
            for row in rows:
                org = row["MAN_ORGANISATION_NAME"].strip()
                found.setdefault(org, set()).add(cls)
    return {k: sorted(v) for k, v in sorted(found.items())}


def mhra_watch():
    try:
        now = pard_manufacturers()
    except Exception as e:  # register down: report it, carry on
        return None, f"Could not read the MHRA register this month ({e})."
    before = json.loads(SNAPSHOT_FILE.read_text()) if SNAPSHOT_FILE.exists() else {}
    prev = before.get("manufacturers", {})
    if not prev:
        SNAPSHOT_FILE.write_text(json.dumps({"searched": str(today()), "deviceNames": DEVICE_NAMES,
                                             "manufacturers": now}, indent=2) + "\n")
        return now, ("- First run: snapshot saved. Manufacturers currently registered: "
                     + ", ".join(f"{o} ({', '.join(c)})" for o, c in now.items()) + ".")
    lines = []
    for org, cls in now.items():
        if org not in prev:
            lines.append(f"- NEW on the register: **{org}** ({', '.join(cls)})")
        elif prev[org] != cls:
            lines.append(f"- Class changed: **{org}**: {', '.join(prev[org])} → {', '.join(cls)}")
    for org in prev:
        if org not in now:
            lines.append(f"- No longer listed: **{org}**")
    SNAPSHOT_FILE.write_text(json.dumps({"searched": str(today()), "deviceNames": DEVICE_NAMES,
                                         "manufacturers": now}, indent=2) + "\n")
    return now, "\n".join(lines) or "- No changes on the MHRA register since last month."


# ---------- 2. Claude web check ----------
PROMPT = """You are the monthly fact-checker for "AI Dental Radiograph Compare", a free UK comparison of AI software that reads dental radiographs (bitewings, periapicals, OPGs, CBCT).

Today is {today}. The data was last checked on {checked}.

Here is the current data for every tool (JSON):
{tools}

Manufacturers currently on the MHRA register for "Dental x-ray image interpretive software":
{mhra}

Your job:
1. For each tool, use web search and web fetch to check its own website, pricing page, terms or data processing page, and recent news (since {checked}). Look for anything that has changed: UK availability, price, free trial, practice software integrations, regulatory status (MHRA, FDA, CE/MDR), data and training terms, ownership or rebrands, and important news.
2. Search for AI radiograph tools that are new to the UK market or not in the list yet (check the MHRA manufacturers above that are not in the data, UK dental press, and vendor announcements). Include only software that analyses dental radiographs.
3. Only report a change when a source you actually opened supports it. Do not guess. If you could not check a tool, say so.

Write UK English. Never include patient data.

Finish your answer with ONE JSON object in a ```json fenced block, in exactly this shape:
{{
  "summary": "2-4 plain sentences on what changed this month",
  "changes": [{{"tool_id": "...", "field": "...", "old": "...", "new": "...", "why": "...", "source": "https://..."}}],
  "new_tools": [{{"name": "...", "company": "...", "uk_status": "...", "why_relevant": "...", "source": "https://..."}}],
  "unchanged": ["tool_id", "..."],
  "could_not_check": [{{"tool_id": "...", "reason": "..."}}]
}}
For "changes", use field names from the data. For list fields (pms) give "new" as a JSON list; for true/false fields give true or false; for gbp give a number or null. Keep text fields in the same style and length as the existing data."""


def ask_claude(tools_json, mhra_now):
    client = anthropic.Anthropic()
    tools = [
        {"type": "web_search_20260209", "name": "web_search", "max_uses": 60,
         "user_location": {"type": "approximate", "country": "GB"}},
        {"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": 40},
    ]
    user = PROMPT.format(today=nice_date(today()), checked=tools_json["checked"],
                         tools=json.dumps(tools_json["tools"], ensure_ascii=False),
                         mhra=json.dumps(mhra_now or {}, ensure_ascii=False))
    messages = [{"role": "user", "content": user}]
    for _ in range(10):  # resume after pause_turn, at most 10 times
        with client.beta.messages.stream(
            model=MODEL,
            max_tokens=64000,
            thinking={"type": "adaptive"},
            output_config={"effort": "high"},
            tools=tools,
            messages=messages,
            betas=["server-side-fallback-2026-07-01"],
            extra_body={"fallbacks": "default"},
        ) as stream:
            msg = stream.get_final_message()
        if msg.stop_reason == "pause_turn":
            messages = [messages[0], {"role": "assistant", "content": msg.content}]
            continue
        if msg.stop_reason == "refusal":
            raise SystemExit("Claude declined the request; no changes made.")
        break
    text = "".join(b.text for b in msg.content if b.type == "text")
    m = re.findall(r"```json\s*(\{.*?\})\s*```", text, re.S)
    if not m:
        raise SystemExit("No JSON result found in Claude's answer:\n" + text[-2000:])
    return json.loads(m[-1]), msg.usage


# ---------- 3. Apply + report ----------
def apply_changes(data, changes):
    by_id = {t["id"]: t for t in data["tools"]}
    applied, held = [], []
    for c in changes:
        t, f = by_id.get(c.get("tool_id")), c.get("field")
        if t is not None and f in SAFE_FIELDS and c.get("source", "").startswith("http"):
            t[f] = c.get("new")
            src = t.setdefault("src", [])
            if c["source"] not in src:
                src.append(c["source"])
            applied.append(c)
        else:
            held.append(c)
    return applied, held


def fmt_change(c):
    return (f"- **{c.get('tool_id')}** · `{c.get('field')}`: {c.get('old')!s} → {c.get('new')!s}\n"
            f"  - Why: {c.get('why', '')}\n  - Source: {c.get('source', '')}")


def main():
    data = json.loads(TOOLS_FILE.read_text())
    mhra_now, mhra_lines = mhra_watch()
    result, usage = ask_claude(data, mhra_now)
    applied, held = apply_changes(data, result.get("changes", []))
    data["checked"] = nice_date(today())
    TOOLS_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")

    parts = [f"# Monthly check · {nice_date(today())}", "", result.get("summary", ""), "",
             "## MHRA register", mhra_lines, "",
             f"## Changes applied to tools.json ({len(applied)})",
             "\n".join(map(fmt_change, applied)) or "- None.", "",
             f"## Changes to look at by hand ({len(held)})",
             "\n".join(map(fmt_change, held)) or "- None.", "",
             f"## Possible new tools ({len(result.get('new_tools', []))})"]
    for n in result.get("new_tools", []):
        parts.append(f"- **{n.get('name')}** ({n.get('company')}) · UK: {n.get('uk_status')}\n"
                     f"  - {n.get('why_relevant')}\n  - Source: {n.get('source')}")
    if not result.get("new_tools"):
        parts.append("- None found.")
    parts += ["", "## Could not check"]
    parts += [f"- **{c.get('tool_id')}**: {c.get('reason')}" for c in result.get("could_not_check", [])] or ["- Nothing."]
    parts += ["", "---", "Merge this pull request to publish the changes and the new “last checked” date. "
              "Close it to discard them. Edit `data/tools.json` in this pull request to fix anything first.",
              "", f"<sub>Model: {MODEL} · input tokens {usage.input_tokens} · output tokens {usage.output_tokens}</sub>"]
    REPORTS.mkdir(exist_ok=True)
    report = REPORTS / f"{today():%Y-%m}.md"
    report.write_text("\n".join(parts) + "\n")
    print(report)


if __name__ == "__main__":
    sys.exit(main())
