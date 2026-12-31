import { useEffect, useRef, useState } from "react";
import { Bot, Send, Wrench, User as UserIcon, Plus, Sparkles } from "lucide-react";
import { api, errorMessage } from "../services/api";
import { PageHeader } from "../components/PageHeader";
import { Badge, EmptyState, ErrorBanner } from "../components/ui";
import type { AnalystToolCall, ChatResponse, Conversation, MonitoringSession } from "../types/api";

interface Message {
  role: "user" | "assistant";
  content: string;
  tool_calls?: AnalystToolCall[];
  backend?: string;
}

/** Never render internal user identifiers in chat tool-call transcripts. */
function sanitizeToolArguments(args: Record<string, unknown>): Record<string, unknown> {
  const { user_id: _userId, ...safe } = args ?? {};
  return safe;
}

const SUGGESTED = [
  "What objects were detected?",
  "How many vehicle observations were recorded?",
  "Was anyone detected near the main gate?",
  "Which security alerts were generated?",
  "Show the frames associated with the blue pickup truck.",
  "Were there any drone safety concerns?",
  "Summarize the monitoring session.",
];

export default function AnalystPage() {
  const [sessions, setSessions] = useState<MonitoringSession[]>([]);
  const [sessionId, setSessionId] = useState("");
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [scopeNotice, setScopeNotice] = useState<string | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    // UX-02 fix: surface initial-load failures instead of silently leaving
    // empty state (which users would misread as "no data").
    // Default to "All sessions" so the first question never queries an
    // arbitrarily selected (often telemetry-only, empty) session.
    api.get<MonitoringSession[]>("/monitoring/sessions").then((r) => {
      setSessions(r.data);
    }).catch((e) => {
      setError(errorMessage(e, "Failed to load monitoring sessions"));
    });
    api.get<Conversation[]>("/analyst/conversations").then((r) => setConversations(r.data)).catch(() => {
      // Conversations list failure is non-fatal; chat will surface errors.
    });
  }, []);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages]);

  const loadConversation = async (id: string) => {
    setConversationId(id);
    setError(null);
    setScopeNotice(null);
    try {
      const res = await api.get(`/analyst/conversations/${id}`);
      setMessages(
        res.data.messages.map((m: { role: string; content: string; tool_calls: AnalystToolCall[] }) => ({
          role: m.role as "user" | "assistant",
          content: m.content,
          tool_calls: m.tool_calls ?? [],
        }))
      );
    } catch (e) {
      setError(errorMessage(e, "Failed to load conversation"));
    }
  };

  const ask = async (question: string) => {
    const text = question.trim();
    if (!text || loading) return;
    setInput("");
    setError(null);
    setLoading(true);
    setMessages((m) => [...m, { role: "user", content: text }]);
    try {
      const res = await api.post<ChatResponse>("/analyst/chat", {
        question: text,
        session_id: sessionId || undefined,
        conversation_id: conversationId ?? undefined,
      });
      setConversationId(res.data.conversation_id);
      setMessages((m) => [
        ...m,
        {
          role: "assistant",
          content: res.data.answer,
          tool_calls: res.data.tool_calls,
          backend: res.data.model_backend,
        },
      ]);
      api.get<Conversation[]>("/analyst/conversations").then((r) => setConversations(r.data));
    } catch (e) {
      setError(errorMessage(e, "The analyst request failed"));
      setMessages((m) => [
        ...m,
        { role: "assistant", content: "I couldn't process that question. Please try again." },
      ]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <div>
      <PageHeader
        title="AI Security Analyst"
        description="Ask evidence-backed questions about stored monitoring data. This walkthrough uses the local deterministic-planner and database tools; no external language model is called."
      />

      {error && <div className="mb-4"><ErrorBanner message={error} onDismiss={() => setError(null)} /></div>}
      {scopeNotice && (
        <div className="mb-4 rounded-lg border border-brand-200 bg-brand-50 px-4 py-2.5 text-xs text-brand-800 flex items-center justify-between gap-3">
          <span>{scopeNotice}</span>
          <button className="font-semibold hover:underline" onClick={() => setScopeNotice(null)}>Dismiss</button>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-4">
        {/* Conversations */}
        <div className="card h-fit p-5 lg:col-span-1">
          <div className="flex items-center justify-between">
            <h2 className="font-display text-base font-semibold">Conversations</h2>
            {conversationId && (
              <button
                className="text-ink-400 hover:text-brand-600"
                onClick={() => {
                  setConversationId(null);
                  setMessages([]);
                  setScopeNotice(null);
                }}
                title="New conversation"
              >
                <Plus className="h-4 w-4" />
              </button>
            )}
          </div>
          <div className="mt-3 space-y-1.5">
            {conversations.length === 0 && (
              <p className="text-xs text-ink-400">No conversations yet.</p>
            )}
            {conversations.map((c) => (
              <button
                key={c.id}
                onClick={() => loadConversation(c.id)}
                className={`block w-full rounded-lg px-3 py-2 text-left text-xs transition-colors ${
                  conversationId === c.id
                    ? "bg-brand-50 text-brand-800"
                    : "text-ink-500 hover:bg-canvas"
                }`}
              >
                <span className="block truncate font-medium">{c.title}</span>
                <span className="text-ink-400">{c.message_count} messages</span>
              </button>
            ))}
          </div>
        </div>

        {/* Chat */}
        <div className="card flex flex-col lg:col-span-3" style={{ height: "70vh", minHeight: 420 }}>
          <div className="border-b border-line p-4">
            <div className="flex flex-wrap items-center gap-2">
              <label className="text-xs font-semibold uppercase tracking-wide text-ink-400">
                Monitoring session
              </label>
              <select
                className="input w-auto py-1.5 text-xs"
                value={sessionId}
                onChange={(e) => {
                  const next = e.target.value;
                  setSessionId(next);
                  if (messages.length > 0) {
                    setScopeNotice(
                      `Scope changed to ${next ? sessions.find((s) => s.id === next)?.name ?? "selected session" : "All sessions"}. Previous answers remain from the earlier scope.`
                    );
                  }
                }}
              >
                <option value="">All sessions</option>
                {sessions.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
              </select>
              <span className="text-[11px] text-ink-400">
                Scope: {sessionId ? sessions.find((s) => s.id === sessionId)?.name ?? "Session" : "All sessions"}
              </span>
              {messages.length > 0 && (
                <Badge tone="info">
                  <Sparkles className="h-3.5 w-3.5" /> evidence-backed
                </Badge>
              )}
            </div>
          </div>

          <div ref={scrollRef} className="flex-1 space-y-4 overflow-auto p-4">
            {messages.length === 0 ? (
              <div className="flex h-full items-center justify-center">
                <div className="max-w-md text-center">
                  <span className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-navy-900 text-brand-300">
                    <Bot className="h-6 w-6" />
                  </span>
                  <h3 className="mt-4 font-display text-base font-semibold">AI Security Analyst</h3>
                  <p className="mt-1.5 text-sm text-ink-500">
                    Ask about objects, events, alerts, telemetry or time ranges. Answers are grounded
                    in stored records.
                  </p>
                  <div className="mt-5 flex flex-wrap justify-center gap-2">
                    {SUGGESTED.slice(0, 4).map((q) => (
                      <button
                        key={q}
                        className="rounded-full border border-line bg-white px-3 py-1.5 text-xs text-ink-700 transition-colors hover:border-brand-300 hover:text-brand-700"
                        onClick={() => ask(q)}
                      >
                        {q}
                      </button>
                    ))}
                  </div>
                </div>
              </div>
            ) : (
              messages.map((m, i) => (
                <div key={i} className={`flex gap-3 ${m.role === "user" ? "justify-end" : ""}`}>
                  {m.role === "assistant" && (
                    <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-navy-900 text-brand-300">
                      <Bot className="h-4 w-4" />
                    </span>
                  )}
                  <div className={`max-w-[80%] rounded-2xl px-4 py-3 text-sm ${
                    m.role === "user"
                      ? "bg-brand-600 text-white"
                      : "border border-line bg-white text-ink-900"
                  }`}>
                    <p className="whitespace-pre-wrap leading-relaxed">{m.content}</p>
                    {m.tool_calls && m.tool_calls.length > 0 && (
                      <div className="mt-3 border-t border-line/70 pt-2">
                        <p className="flex items-center gap-1.5 text-[11px] font-medium text-ink-400">
                          <Wrench className="h-3 w-3" /> Database tools used
                        </p>
                        <ul className="mt-1 space-y-1">
                          {m.tool_calls.map((tc, j) => (
                            <li key={j} className="font-mono text-[11px] text-ink-500">
                              {tc.tool}({JSON.stringify(sanitizeToolArguments(tc.arguments))})
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                    {m.backend && (
                      <div className="mt-2">
                        <Badge tone="info">Provider: {m.backend}</Badge>
                      </div>
                    )}
                  </div>
                  {m.role === "user" && (
                    <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-brand-50 text-brand-600">
                      <UserIcon className="h-4 w-4" />
                    </span>
                  )}
                </div>
              ))
            )}
            {loading && (
              <div className="flex gap-3">
                <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-navy-900 text-brand-300">
                  <Bot className="h-4 w-4 animate-pulse" />
                </span>
                <div className="rounded-2xl border border-line bg-white px-4 py-3 text-sm text-ink-500">
                  Retrieving records and composing an answer…
                </div>
              </div>
            )}
          </div>

          <div className="border-t border-line p-4">
            {messages.length === 0 && (
              <div className="mb-3 flex flex-wrap gap-1.5">
                {SUGGESTED.slice(4).map((q) => (
                  <button
                    key={q}
                    className="rounded-full border border-line bg-white px-3 py-1.5 text-xs text-ink-700 hover:border-brand-300 hover:text-brand-700"
                    onClick={() => ask(q)}
                  >
                    {q}
                  </button>
                ))}
              </div>
            )}
            <form
              onSubmit={(e) => {
                e.preventDefault();
                ask(input);
              }}
              className="flex gap-2"
            >
              <input
                className="input"
                placeholder="Ask about the monitoring data…"
                value={input}
                onChange={(e) => setInput(e.target.value)}
              />
              <button type="submit" className="btn-primary shrink-0" disabled={loading || !input.trim()}>
                <Send className="h-4 w-4" />
              </button>
            </form>
          </div>
        </div>
      </div>
    </div>
  );
}
