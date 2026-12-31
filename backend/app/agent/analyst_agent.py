"""AI Security Analyst agent.

Architecture: a ReAct-style tool-calling loop.

- When LLM_API_KEY is configured, the agent uses an OpenAI-compatible chat
  completion endpoint with native function/tool calling. The LLM decides which
  tools to call; tool results are fed back until it produces a final answer.
- Without an LLM key, a deterministic planner performs intent classification
  and selects the same tools, then composes an evidence-backed answer. This
  keeps the agent fully functional offline and guarantees that every answer is
  derived from database records (no fabrication).

Conversations and messages are persisted for follow-up questions.
"""
from __future__ import annotations

import json
import logging
import re
import urllib.error
import urllib.request
import uuid
from datetime import datetime, time, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.prompts import SYSTEM_PROMPT
from app.agent.tools import TOOL_FUNCTIONS, TOOL_SCHEMAS
from app.core.config import settings
from app.database.models import AgentConversation, AgentMessage
from app.schemas.domain import ToolCallRecord

logger = logging.getLogger(__name__)

MAX_TOOL_STEPS = 5


def _tool_result_summary(result: dict) -> str:
    return json.dumps(result, default=str)[:400]


class AnalystAgent:
    def __init__(self) -> None:
        self.backend = "deterministic-planner"
        if settings.llm_api_key:
            self.backend = f"llm:{settings.llm_model}"

    # ------------------------------------------------------------ public API
    def chat(
        self,
        db: Session,
        user_id: str,
        question: str,
        session_id: str | None = None,
        conversation_id: str | None = None,
    ) -> dict:
        conversation = self._get_or_create_conversation(db, user_id, session_id, conversation_id, question)
        db.add(AgentMessage(conversation_id=conversation.id, role="user", content=question))
        db.commit()

        backend_used = self.backend
        if self.backend.startswith("llm"):
            try:
                answer, tool_records, evidence = self._llm_loop(db, conversation, question, session_id, user_id)
            except Exception as exc:  # LLM unavailable -> deterministic fallback
                logger.warning("LLM agent failed (%s); using deterministic planner", exc)
                answer, tool_records, evidence = self._planner(db, question, session_id, user_id)
                tool_records = [r.model_dump() for r in tool_records]
                backend_used = "deterministic-planner (llm-error)"
        else:
            answer, tool_records, evidence = self._planner(db, question, session_id, user_id)
            tool_records = [r.model_dump() for r in tool_records]
            backend_used = "deterministic-planner"

        db.add(
            AgentMessage(
                conversation_id=conversation.id,
                role="assistant",
                content=answer,
                tool_calls=tool_records,
            )
        )
        db.commit()
        return {
            "conversation_id": conversation.id,
            "answer": answer,
            "tool_calls": tool_records,
            "evidence": evidence,
            "model_backend": backend_used,
        }

    # ------------------------------------------------------------ persistence
    def _get_or_create_conversation(
        self,
        db: Session,
        user_id: str,
        session_id: str | None,
        conversation_id: str | None,
        question: str,
    ) -> AgentConversation:
        if conversation_id:
            # SEC-02 fix: a supplied conversation ID must belong to the
            # caller. A foreign ID is rejected (returns None -> new conversation
            # is created instead of appending to another user's history).
            conv = db.execute(
                select(AgentConversation).where(
                    AgentConversation.id == conversation_id,
                    AgentConversation.user_id == user_id,
                )
            ).scalars().first()
            if conv is not None:
                # Keep conversation titles representative of the ongoing
                # discussion: if the title is still the verbatim first
                # question, refresh it on follow-up turns so distinct threads
                # started with the same suggested prompt are distinguishable.
                prior = db.execute(
                    select(AgentMessage)
                    .where(
                        AgentMessage.conversation_id == conv.id,
                        AgentMessage.role == "user",
                    )
                    .order_by(AgentMessage.created_at.asc())
                ).scalars().all()
                if prior and conv.title == prior[0].content[:80]:
                    conv.title = question[:80]
                    db.commit()
                return conv
            # Foreign conversation ID: do not reuse it; start a fresh one.
        conv = AgentConversation(
            user_id=user_id,
            session_id=session_id,
            title=question[:80],
        )
        db.add(conv)
        db.commit()
        db.refresh(conv)
        return conv

    def list_conversations(self, db: Session, user_id: str) -> list[dict]:
        rows = db.execute(
            select(AgentConversation)
            .where(AgentConversation.user_id == user_id)
            .order_by(AgentConversation.created_at.desc())
            .limit(50)
        ).scalars().all()
        out = []
        for c in rows:
            n = db.execute(
                select(AgentMessage.id).where(AgentMessage.conversation_id == c.id)
            ).all()
            out.append(
                {
                    "id": c.id,
                    "title": c.title,
                    "session_id": c.session_id,
                    "created_at": c.created_at.isoformat(),
                    "message_count": len(n),
                }
            )
        return out

    def get_conversation(self, db: Session, user_id: str, conversation_id: str) -> dict | None:
        conv = db.get(AgentConversation, conversation_id)
        if conv is None or conv.user_id != user_id:
            return None
        msgs = db.execute(
            select(AgentMessage)
            .where(AgentMessage.conversation_id == conv.id)
            .order_by(AgentMessage.created_at)
        ).scalars().all()
        return {
            "id": conv.id,
            "title": conv.title,
            "session_id": conv.session_id,
            "created_at": conv.created_at.isoformat(),
            "message_count": len(msgs),
            "messages": [
                {
                    "id": m.id,
                    "role": m.role,
                    "content": m.content,
                    "tool_calls": m.tool_calls or [],
                    "created_at": m.created_at.isoformat(),
                }
                for m in msgs
            ],
        }

    # ------------------------------------------------------------ LLM loop
    def _llm_loop(self, db: Session, conversation, question: str, session_id: str | None, user_id: str):
        session_ctx = ""
        if session_id:
            ctx = TOOL_FUNCTIONS["get_session_context"](db, session_id, user_id=user_id)
            session_ctx = ctx.get("context", {}).get("frames_total", "unknown")
        user_prompt = f"Session frames indexed: {session_ctx}\nQuestion: {question}"
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ]
        tool_records: list[dict] = []
        evidence: dict = {}

        for _ in range(MAX_TOOL_STEPS):
            data = self._llm_request(messages, tools=TOOL_SCHEMAS)
            choice = data["choices"][0]["message"]
            tool_calls = choice.get("tool_calls") or []
            if not tool_calls:
                return choice.get("content", ""), tool_records, evidence
            messages.append(choice)
            for tc in tool_calls:
                fn = tc["function"]["name"]
                try:
                    args = json.loads(tc["function"].get("arguments") or "{}")
                except json.JSONDecodeError:
                    args = {}
                if session_id and args.get("session_id") is None and fn not in ("summarize_session", "get_session_context"):
                    args["session_id"] = session_id
                args.setdefault("user_id", user_id)
                func = TOOL_FUNCTIONS.get(fn)
                if func is None:
                    result = {"error": f"unknown tool {fn}"}
                else:
                    try:
                        result = func(db, **args)
                    except Exception as exc:
                        result = {"error": str(exc)[:300]}
                evidence[fn] = result
                tool_records.append(
                    {
                        "tool": fn,
                        "arguments": args,
                        "result_summary": _tool_result_summary(result),
                    }
                )
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc["id"],
                        "content": _tool_result_summary(result),
                    }
                )
        # Step budget exhausted: ask for a final answer.
        messages.append({"role": "user", "content": "Provide your final answer based only on the tool results above."})
        data = self._llm_request(messages, tools=None)
        return data["choices"][0]["message"].get("content", ""), tool_records, evidence

    def _llm_request(self, messages: list[dict], tools=None) -> dict:
        payload: dict = {
            "model": settings.llm_model,
            "messages": messages,
            "temperature": 0.2,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        req = urllib.request.Request(
            f"{settings.llm_base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {settings.llm_api_key}",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.URLError as exc:
            raise RuntimeError(f"LLM request failed: {exc}") from exc

    # ------------------------------------------------------------ deterministic planner
    def _planner(self, db: Session, question: str, session_id: str | None, user_id: str):
        q = question.lower()
        records: list[ToolCallRecord] = []
        evidence: dict = {}

        def run(tool: str, args: dict) -> dict:
            if session_id and args.get("session_id") is None:
                args["session_id"] = session_id
            args.setdefault("user_id", user_id)
            result = TOOL_FUNCTIONS[tool](db, **args)
            evidence[tool] = result
            records.append(
                ToolCallRecord(tool=tool, arguments=args, result_summary=_tool_result_summary(result))
            )
            return result

        today = datetime.now(timezone.utc).date()

        # Answer recommendation questions from the action stored with the
        # applicable rule-generated alert; never synthesize an action.
        if (
            re.search(r"\b(recommend|recommendation|recommended|action|advice)\b", q)
            and re.search(r"\b(alert|safety|drone|battery|vehicle|loiter|restricted)\b", q)
        ):
            res = run("get_alerts", {})
            alerts = res["results"]
            if not alerts:
                return "No alert with a recorded recommendation was found for this session.", records, evidence
            lines = []
            for alert in alerts:
                line = f"- [{alert['severity']}] {alert['message']}"
                action = alert.get("recommended_action")
                if action:
                    line += f" Recommended action: {action}"
                else:
                    line += " No recommended action is recorded."
                lines.append(line)
            return "Recorded alert recommendations:\n" + "\n".join(lines), records, evidence

        # 1. Summarize the monitoring session
        if re.search(r"summar|overview|recap", q):
            sid = session_id or self._default_session(db, user_id)
            if sid:
                res = run("summarize_session", {"session_id": sid})
                summary = res["summary"]
                return summary["summary"], records, evidence

        # 2. Drone safety concerns
        if re.search(r"drone|battery|altitude|safety", q):
            res = run("get_events", {"category": "drone_safety_low_battery"})
            res2 = run("get_events", {"category": "drone_safety_high_altitude"})
            events = res["results"] + res2["results"]
            if events:
                lines = [
                    f"- {e['description']} ({e['start_time']})" for e in events
                ]
                return "Yes - the following drone safety events were recorded:\n" + "\n".join(lines), records, evidence
            return ("No drone safety events (battery or altitude) were found in the recorded "
                    "monitoring data."), records, evidence

        # 3. Alerts
        if re.search(r"alert", q):
            res = run("get_alerts", {})
            alerts = res["results"]
            if not alerts:
                return "No security alerts have been generated for this data.", records, evidence
            lines = [
                f"- [{a['severity']}] {a['message']} ({a['created_at']})"
                for a in alerts
            ]
            return f"{len(alerts)} security alert(s) were generated:\n" + "\n".join(lines), records, evidence

        # 4. Count observations ("how many truck/vehicle/person")
        m = re.search(r"how many (\w+)", q)
        if m and any(k in q for k in ("observ", "record", "frame", "detect", "truck", "vehicle", "person")):
            thing = m.group(1)
            if thing in ("vehicles", "vehicle"):
                res = run("count_objects", {"object_type": "vehicle"})
                return (f"{res['count']} vehicle observation(s) were recorded in the indexed data."), records, evidence
            if thing in ("persons", "people", "person"):
                res = run("count_objects", {"object_type": "person"})
                return (f"{res['count']} person observation(s) were recorded in the indexed data."), records, evidence
            # e.g. "how many truck observations" -> description search
            res = run("search_frames", {"query": thing})
            return (f"{res['count']} frame(s) matched '{thing}' in the frame index."), records, evidence

        # 5. Objects detected
        if re.search(r"what objects|objects were detected|what was detected", q):
            res = run("get_object_observations", {})
            obs = res["results"]
            if not obs:
                return "No object observations were found in the indexed frames.", records, evidence
            lines = [f"- {o['description']} ({o['category']})" for o in obs]
            return "Detected objects in the indexed frames:\n" + "\n".join(lines), records, evidence

        # 6. Vehicle details ("which vehicle")
        if re.search(r"which vehicle|what vehicle|vehicle was", q):
            res = run("get_object_observations", {"object_type": "vehicle"})
            obs = res["results"]
            if not obs:
                return "No vehicles were recorded in the indexed frames.", records, evidence
            lines = [f"- {o['description']} (attributes: {o['attributes']})" for o in obs]
            return "Vehicles detected:\n" + "\n".join(lines), records, evidence

        # 7. Person location ("where was the person")
        if re.search(r"where was the person|person located|where.*person", q):
            res = run("search_frames", {"object_type": "person"})
            frames = res["results"]
            if not frames:
                return "No person observations were found in the indexed frames.", records, evidence
            lines = [f"- {f['timestamp']} at {f['location']} (frame {f['frame_id']})" for f in frames]
            return "Person observations and locations:\n" + "\n".join(lines), records, evidence

        # 8. Time-window questions ("between ... and ...", "after midnight")
        start_dt = end_dt = None
        if re.search(r"after midnight|after 12 ?am|between 12 ?am and", q):
            start_dt = datetime.combine(today, time(0, 0))
            end_dt = datetime.combine(today, time(1, 0))
        elif re.search(r"between", q):
            hhmm = re.findall(r"(\d{1,2}):(\d{2})", q)
            if len(hhmm) >= 2:
                start_dt = datetime.combine(today, time(int(hhmm[0][0]), int(hhmm[0][1])))
                end_dt = datetime.combine(today, time(int(hhmm[1][0]), int(hhmm[1][1])))
        if start_dt and end_dt:
            ev = run("get_events", {})
            ev_events = [e for e in ev["results"] if start_dt <= _parse(e["start_time"]) <= end_dt]
            fr = run(
                "search_frames",
                {"start_time": start_dt.isoformat(sep=" "), "end_time": end_dt.isoformat(sep=" ")},
            )
            fr_frames = fr["results"]
            if not ev_events and not fr_frames:
                return (f"No recorded events or frames were found between "
                        f"{start_dt.strftime('%I:%M %p')} and {end_dt.strftime('%I:%M %p')}."), records, evidence
            lines = [f"- Event: {e['description']} ({e['start_time']})" for e in ev_events]
            lines += [f"- Frame {f['frame_id']}: {f['caption'][:100]} ({f['timestamp']})" for f in fr_frames]
            return (f"Activity between {start_dt.strftime('%I:%M %p')} and "
                    f"{end_dt.strftime('%I:%M %p')}):\n" + "\n".join(lines)), records, evidence

        # 9. "main gate" / location-based person question
        if "main gate" in q or "main_gate" in q:
            res = run("search_frames", {"object_type": "person", "location": "main_gate"})
            frames = res["results"]
            if not frames:
                return ("No person observations near the main gate were found in the indexed frames.",
                        records, evidence)
            lines = [f"- {f['timestamp']} (frame {f['frame_id']}): {f['caption'][:100]}" for f in frames]
            return "Person observations near the main gate:\n" + "\n".join(lines), records, evidence

        # 10. Frames for a described object ("frames associated with the blue truck")
        if re.search(r"show|frames", q) and re.search(r"truck|vehicle|person|blue", q):
            tokens = [t for t in re.findall(r"[a-z]+", q) if t in ("blue", "truck", "vehicle", "red", "white", "person")]
            query = " ".join(tokens) or "vehicle"
            res = run("search_frames", {"query": query})
            frames = res["results"]
            if not frames:
                return (f"No indexed frames match '{query}'. The database does not contain "
                        "sufficient evidence for this query."), records, evidence
            lines = [
                f"- Frame {f['frame_id']} @ {f['timestamp']} @ {f['location']}: {f['caption'][:100]}"
                for f in frames
            ]
            return f"Frames matching '{query}':\n" + "\n".join(lines), records, evidence

        # 11. "What happened next?" follow-up
        if re.search(r"what happened next|happened next|following|after that", q):
            ev = run("get_events", {})
            events = sorted(ev["results"], key=lambda e: e["start_time"])
            if not events:
                return "No further events are recorded in the session.", records, evidence
            last = events[-1]
            lines = [f"- {e['description']} ({e['start_time']})" for e in events if e["start_time"] >= last["start_time"]]
            return "Subsequent recorded activity:\n" + "\n".join(lines), records, evidence

        # 12. Suspicious activity
        if re.search(r"suspicious|other activities", q):
            res = run("get_events", {})
            suspicious_cats = {"loitering", "restricted_zone_entry", "unusual_time_activity", "repeated_vehicle_entry"}
            events = [e for e in res["results"] if e["category"] in suspicious_cats]
            if not events:
                return "No suspicious-activity events were recorded.", records, evidence
            lines = [f"- {e['description']} ({e['start_time']})" for e in events]
            return "Suspicious activity recorded:\n" + "\n".join(lines), records, evidence

        # 12b. Events in general
        if re.search(r"event|happen|activit", q):
            res = run("get_events", {})
            events = res["results"]
            if not events:
                return "No events were recorded for this monitoring data.", records, evidence
            lines = [f"- [{e['severity']}] {e['description']} ({e['start_time']})" for e in events]
            return f"{len(events)} event(s) recorded:\n" + "\n".join(lines), records, evidence

        # 13. Telemetry
        if re.search(r"telemetry|battery level|altitude|drone position", q) and "safety" not in q:
            res = run("query_telemetry", {})
            rows = res["results"]
            if not rows:
                return "No telemetry records were found.", records, evidence
            latest = rows[0]
            return (
                f"Latest telemetry: zone {latest['zone']}, altitude {latest['altitude_m']}m, "
                f"battery {latest['battery_pct']}%, speed {latest['speed_mps']} m/s, "
                f"heading {latest['heading_deg']}° at {latest['timestamp']} "
                f"(simulated data: {latest['is_simulated']})."
            ), records, evidence

        # 14. Generic fallback: session context
        if session_id:
            res = run("get_session_context", {"session_id": session_id})
            ctx = res["context"]
            return (
                f"Session context: {ctx['frames_total']} indexed frames, "
                f"{len(ctx['events'])} events, {len(ctx['alerts'])} alerts. "
                "Ask a specific question about objects, events, alerts, telemetry or a time range."
            ), records, evidence
        return (
            "I could not find stored records that answer this question. The database does "
            "not contain sufficient evidence - try asking about objects, events, alerts, "
            "telemetry, a location, or a time range."
        ), records, evidence

    def _default_session(self, db: Session, user_id: str) -> str | None:
        from app.database.models import MonitoringSession

        row = db.execute(
            select(MonitoringSession.id)
            .where(MonitoringSession.user_id == user_id)
            .order_by(MonitoringSession.created_at.desc())
            .limit(1)
        ).scalars().first()
        return row


def _parse(ts: str) -> datetime:
    try:
        return datetime.fromisoformat(ts)
    except ValueError:
        return datetime.now(timezone.utc)


analyst_agent = AnalystAgent()
