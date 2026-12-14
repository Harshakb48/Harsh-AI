import { useState, type FormEvent } from "react";
import MarkdownMessage from "./MarkdownMessage";

type AgentResponse = {
  run_id: number;
  status: string;
  task: string;
  tool: string;
  tool_label: string;
  result: string;
};
type RequestFn = <T,>(path: string, options?: RequestInit) => Promise<T>;

export default function AgentWorkspace({ request }: { request: RequestFn }) {
  const [task, setTask] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<AgentResponse | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!task.trim() || busy) return;
    setBusy(true);
    setError("");
    setResult(null);
    try {
      const response = await request<AgentResponse>("/api/agent/execute/", {
        method: "POST",
        body: JSON.stringify({ task: task.trim() }),
      });
      setResult(response);
    } catch (err) {
      setError(err instanceof Error ? err.message : "The agent could not complete this task.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="agent-workspace">
      <div className="agent-hero">
        <div className="agent-orb"><span>✳</span></div>
        <span className="auth-kicker">HARSH AI · AGENT WORKSPACE</span>
        <h1>Give your task to an agent.</h1>
        <p>I'll understand your request, choose a safe tool, and show you what I did.</p>
      </div>
      <div className="agent-capabilities">
        <article><span className="agent-tool-icon">＋</span><div><strong>Calculator</strong><small>Work through basic arithmetic</small></div></article>
        <article><span className="agent-tool-icon">≡</span><div><strong>Text summarizer</strong><small>Turn longer text into key points</small></div></article>
        <article><span className="agent-tool-icon">◷</span><div><strong>Date & time</strong><small>Get the current local server time</small></div></article>
      </div>
      <form className="agent-task-form" onSubmit={submit}>
        <label htmlFor="agent-task">What would you like me to do?</label>
        <textarea id="agent-task" value={task} onChange={(event) => setTask(event.target.value)} placeholder={'Examples:\nCalculate (125 * 8) / 4\nSummarize this text: ...\nWhat is the current date and time?'} rows={5} maxLength={12000} disabled={busy}/>
        <div className="agent-form-footer"><small>{task.length.toLocaleString()} / 12,000</small><button type="submit" disabled={!task.trim() || busy}>{busy ? <><span className="button-spinner"/> Working…</> : <>Run agent <span>↗</span></>}</button></div>
      </form>
      {error && <div className="agent-error" role="alert">{error}</div>}
      {busy && <div className="agent-running"><span className="large-spinner"/><div><strong>Agent is working</strong><small>Understanding your task and selecting a tool…</small></div></div>}
      {result && <section className="agent-result" aria-live="polite">
        <div className="agent-result-head"><div><span className="agent-result-check">✓</span><div><strong>Task completed</strong><small>Run #{result.run_id} · {result.status}</small></div></div><button type="button" onClick={() => void navigator.clipboard.writeText(result.result)}>Copy result</button></div>
        <div className="agent-used-tool"><span>TOOL USED</span><strong>{result.tool_label}</strong></div>
        <div className="agent-result-body"><MarkdownMessage content={result.result}/></div>
      </section>}
      <p className="agent-note">The agent can only use the three tools listed above. It cannot run shell commands, access files, or make external changes.</p>
    </section>
  );
}
