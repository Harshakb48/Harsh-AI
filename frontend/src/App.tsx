import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import MarkdownMessage from "./MarkdownMessage";
import AgentWorkspace from "./AgentWorkspace";
import "./App.css";

type User = { email: string };
type Message = { id: number; role: "user" | "assistant"; content: string; pending?: boolean; error?: boolean };
type Conversation = { id: number | string; title: string; messages: Message[]; persisted: boolean; updatedAt?: string };
type AuthMode = "login" | "signup";
type MemoryItem = { id: number; content: string; category: "preference" | "goal" | "fact"; created_at: string; updated_at: string };
type MemorySuggestion = { id: number; content: string; category: "preference" | "goal" | "fact"; status: string; source_conversation_id: number | null; created_at: string };

function BrandMark() {
  return <span className="brand-mark" aria-hidden="true"><i/><i/><i/><i/></span>;
}

function getCookie(name: string) {
  const prefix = `${name}=`;
  return document.cookie.split(";").map((part) => part.trim()).find((part) => part.startsWith(prefix))?.slice(prefix.length) ?? "";
}

async function readResponse<T>(response: Response): Promise<T> {
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const validationMessage = data && typeof data === "object"
      ? Object.values(data).flat().find((value): value is string => typeof value === "string")
      : undefined;
    if (response.status === 401 || response.status === 403) throw new Error(data.error ?? data.detail ?? validationMessage ?? "Your session expired. Please sign in again.");
    throw new Error(data.error ?? data.detail ?? validationMessage ?? "The request could not be completed.");
  }
  return data as T;
}

export default function App() {
  const [user, setUser] = useState<User | null>(null);
  const [checkingSession, setCheckingSession] = useState(true);
  const [authMode, setAuthMode] = useState<AuthMode>("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [authBusy, setAuthBusy] = useState(false);
  const [authError, setAuthError] = useState("");
  const [authSuccess, setAuthSuccess] = useState("");
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeId, setActiveId] = useState<number | string>("welcome");
  const [draft, setDraft] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [loadingHistory, setLoadingHistory] = useState(false);
  const [loadingConversation, setLoadingConversation] = useState(false);
  const [historyError, setHistoryError] = useState("");
  const [chatError, setChatError] = useState("");
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [activeView, setActiveView] = useState<"chat" | "agent">("chat");
  const [search, setSearch] = useState("");
  const [theme, setTheme] = useState<"light" | "dark">(() => {
    const saved = localStorage.getItem("harsh-ai-theme");
    return saved === "dark" || saved === "light" ? saved : "dark";
  });
  const [sidebarCollapsed, setSidebarCollapsed] = useState(false);
  const [memorySettingsOpen, setMemorySettingsOpen] = useState(false);
  const [memoryEnabled, setMemoryEnabled] = useState(false);
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [memorySuggestions, setMemorySuggestions] = useState<MemorySuggestion[]>([]);
  const [memoryLoading, setMemoryLoading] = useState(false);
  const [memoryBusy, setMemoryBusy] = useState(false);
  const [memoryError, setMemoryError] = useState("");
  const [memoryNotice, setMemoryNotice] = useState("");
  const [memoryDrafts, setMemoryDrafts] = useState<Record<number, string>>({});
  const [suggestionDrafts, setSuggestionDrafts] = useState<Record<number, string>>({});
  const requestInFlight = useRef(false);
  const csrfRef = useRef("");
  const composerRef = useRef<HTMLTextAreaElement>(null);
  const messagesEndRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const textarea = composerRef.current;
    if (!textarea) return;
    textarea.style.height = "auto";
    textarea.style.height = `${Math.min(textarea.scrollHeight, 180)}px`;
  }, [draft]);


  const request = useCallback(async <T,>(path: string, options: RequestInit = {}) => {
    const method = (options.method ?? "GET").toUpperCase();
    const headers = new Headers(options.headers);
    headers.set("Accept", "application/json");
    if (options.body) headers.set("Content-Type", "application/json");
    if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
      headers.set("X-CSRFToken", getCookie("csrftoken") || csrfRef.current);
    }
    return readResponse<T>(await fetch(path, { ...options, method, headers, credentials: "include" }));
  }, []);

  const refreshCsrf = useCallback(async () => {
    const result = await request<{ csrfToken: string }>("/api/auth/csrf/");
    csrfRef.current = result.csrfToken;
  }, [request]);

  const loadConversations = useCallback(async () => {
    setLoadingHistory(true);
    setHistoryError("");
    try {
      const data = await request<Array<{ id: number; title: string; updated_at: string }>>("/api/conversations/");
      setConversations(data.map((conversation) => ({ id: conversation.id, title: conversation.title, updatedAt: conversation.updated_at, messages: [], persisted: true })));
    } catch (error) {
      setHistoryError(error instanceof Error ? error.message : "Could not load saved conversations.");
    } finally {
      setLoadingHistory(false);
    }
  }, [request]);

  const loadMemoryData = useCallback(async () => {
    setMemoryLoading(true);
    setMemoryError("");
    try {
      const [preferences, saved, pending] = await Promise.all([
        request<{ enabled: boolean }>("/api/memory/settings/"),
        request<MemoryItem[]>("/api/memories/"),
        request<MemorySuggestion[]>("/api/memory/suggestions/"),
      ]);
      setMemoryEnabled(preferences.enabled);
      setMemories(saved);
      setMemorySuggestions(pending);
      setMemoryDrafts(Object.fromEntries(saved.map((item) => [item.id, item.content])));
      setSuggestionDrafts(Object.fromEntries(pending.map((item) => [item.id, item.content])));
    } catch (error) {
      setMemoryError(error instanceof Error ? error.message : "Could not load memory settings.");
    } finally {
      setMemoryLoading(false);
    }
  }, [request]);

  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem("harsh-ai-theme", theme);
  }, [theme]);

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        await refreshCsrf();
        const session = await request<{ authenticated: boolean; user?: User }>("/api/auth/me/");
        if (active && session.authenticated && session.user) {
          setUser(session.user);
          await loadConversations();
          await loadMemoryData();
        }
      } catch (error) {
        if (active) setAuthError(error instanceof Error ? error.message : "Could not connect to Harsh AI.");
      } finally {
        if (active) setCheckingSession(false);
      }
    })();
    return () => { active = false; };
  }, [loadConversations, loadMemoryData, refreshCsrf, request]);

  const visibleConversations = useMemo(() => {
    const query = search.trim().toLowerCase();
    return conversations.filter((conversation) => !query || conversation.title.toLowerCase().includes(query));
  }, [conversations, search]);
  const groupedConversations = useMemo(() => {
    const today = new Date(); today.setHours(0, 0, 0, 0);
    const yesterday = new Date(today); yesterday.setDate(today.getDate() - 1);
    const weekAgo = new Date(today); weekAgo.setDate(today.getDate() - 7);
    const groups: Record<string, Conversation[]> = { Today: [], Yesterday: [], "Previous 7 days": [], Earlier: [] };
    for (const conversation of visibleConversations) {
      const date = conversation.updatedAt ? new Date(conversation.updatedAt) : new Date();
      date.setHours(0, 0, 0, 0);
      const label = date >= today ? "Today" : date >= yesterday ? "Yesterday" : date >= weekAgo ? "Previous 7 days" : "Earlier";
      groups[label].push(conversation);
    }
    return Object.entries(groups).filter(([, items]) => items.length > 0);
  }, [visibleConversations]);
  const activeConversation = conversations.find((conversation) => conversation.id === activeId) ?? {
    id: "welcome", title: "A new conversation", messages: [], persisted: false,
  };
  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [activeId, activeConversation.messages.length, isLoading]);

  async function submitAuth(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setAuthError("");
    setAuthSuccess("");
    if (!email.trim() || !/^\S+@\S+\.\S+$/.test(email.trim())) {
      setAuthError("Enter a valid email address.");
      return;
    }
    if (password.length < (authMode === "signup" ? 8 : 1)) {
      setAuthError(authMode === "signup" ? "Use at least 8 characters for your password." : "Enter your password.");
      return;
    }
    setAuthBusy(true);
    try {
      await refreshCsrf();
      const result = await request<{ user: User }>(`/api/auth/${authMode === "signup" ? "register" : "login"}/`, {
        method: "POST", body: JSON.stringify({ email: email.trim(), password }),
      });
      setUser(result.user);
      setPassword("");
      await refreshCsrf();
      await loadConversations();
      await loadMemoryData();
      setAuthSuccess(authMode === "signup" ? "Your Harsh AI workspace is ready." : "Welcome back.");
    } catch (error) {
      setAuthError(error instanceof Error ? error.message : "Could not sign in.");
    } finally {
      setAuthBusy(false);
    }
  }

  async function logout() {
    try {
      await refreshCsrf();
      await request("/api/auth/logout/", { method: "POST", body: "{}" });
      setUser(null);
      setActiveView("chat");
      setConversations([]);
      setActiveId("welcome");
      setMemories([]);
      setMemorySuggestions([]);
      setMemoryEnabled(false);
      setAuthMode("login");
      setAuthSuccess("You have been signed out.");
    } catch (error) {
      setHistoryError(error instanceof Error ? error.message : "Could not sign out.");
    }
  }

  async function selectConversation(id: number | string) {
    setActiveId(id);
    setSidebarOpen(false);
    setDraft("");
    setChatError("");
    if (typeof id !== "number" || conversations.find((conversation) => conversation.id === id)?.messages.length) return;
    setLoadingConversation(true);
    try {
      const detail = await request<{ title: string; messages: Message[] }>(`/api/conversations/${id}/`);
      setConversations((items) => items.map((item) => item.id === id ? { ...item, title: detail.title, messages: detail.messages } : item));
    } catch (error) {
      const message = error instanceof Error ? error.message : "Could not load this conversation.";
      setChatError(message);
      if (message.toLowerCase().includes("session")) setUser(null);
    } finally {
      setLoadingConversation(false);
    }
  }

  function newChat() {
    const conversation: Conversation = { id: `draft-${Date.now()}`, title: "New conversation", messages: [], persisted: false };
    setConversations((items) => [conversation, ...items]);
    setActiveId(conversation.id);
    setChatError("");
    setDraft("");
  }

  async function deleteConversation(id: number) {
    try {
      await request(`/api/conversations/${id}/`, { method: "DELETE" });
      setConversations((items) => items.filter((item) => item.id !== id));
      if (activeId === id) setActiveId("welcome");
    } catch (error) {
      setHistoryError(error instanceof Error ? error.message : "Could not delete this conversation.");
    }
  }

  async function setMemoryPreference(enabled: boolean) {
    setMemoryBusy(true);
    setMemoryError("");
    setMemoryNotice("");
    try {
      const result = await request<{ enabled: boolean }>("/api/memory/settings/", {
        method: "PATCH", body: JSON.stringify({ enabled }),
      });
      setMemoryEnabled(result.enabled);
      setMemoryNotice(result.enabled ? "Memory is on. Approved memories may be used when relevant." : "Memory is off. Saved memories will not be sent to Gemini.");
    } catch (error) {
      setMemoryError(error instanceof Error ? error.message : "Could not update memory settings.");
    } finally {
      setMemoryBusy(false);
    }
  }

  async function saveMemory(memory: MemoryItem) {
    setMemoryBusy(true); setMemoryError(""); setMemoryNotice("");
    try {
      const updated = await request<MemoryItem>(`/api/memories/${memory.id}/`, {
        method: "PATCH", body: JSON.stringify({ content: memoryDrafts[memory.id] ?? memory.content }),
      });
      setMemories((items) => items.map((item) => item.id === memory.id ? updated : item));
      setMemoryDrafts((drafts) => ({ ...drafts, [memory.id]: updated.content }));
      setMemoryNotice("Memory updated.");
    } catch (error) {
      setMemoryError(error instanceof Error ? error.message : "Could not update this memory.");
    } finally { setMemoryBusy(false); }
  }

  async function deleteMemory(id: number) {
    setMemoryBusy(true); setMemoryError(""); setMemoryNotice("");
    try {
      await request(`/api/memories/${id}/`, { method: "DELETE" });
      setMemories((items) => items.filter((item) => item.id !== id));
      setMemoryNotice("Memory deleted.");
    } catch (error) {
      setMemoryError(error instanceof Error ? error.message : "Could not delete this memory.");
    } finally { setMemoryBusy(false); }
  }

  async function suggestConversationMemories() {
    if (typeof activeId !== "number") return;
    setMemoryBusy(true); setMemoryError(""); setMemoryNotice("");
    try {
      const result = await request<{ suggestions: MemorySuggestion[] }>(`/api/conversations/${activeId}/memory-suggestions/`, {
        method: "POST", body: JSON.stringify({}),
      });
      setMemorySuggestions((items) => [...result.suggestions, ...items]);
      setSuggestionDrafts((drafts) => ({ ...drafts, ...Object.fromEntries(result.suggestions.map((item) => [item.id, item.content])) }));
      setMemoryNotice(result.suggestions.length ? `${result.suggestions.length} suggestions are ready for your review.` : "No new suitable memories were found.");
    } catch (error) {
      setMemoryError(error instanceof Error ? error.message : "Could not suggest memories from this conversation.");
    } finally { setMemoryBusy(false); }
  }

  async function approveSuggestion(suggestion: MemorySuggestion) {
    setMemoryBusy(true); setMemoryError(""); setMemoryNotice("");
    try {
      const result = await request<{ memory: MemoryItem }>(`/api/memory/suggestions/${suggestion.id}/approve/`, {
        method: "POST", body: JSON.stringify({ content: suggestionDrafts[suggestion.id] ?? suggestion.content }),
      });
      setMemories((items) => [result.memory, ...items]);
      setMemorySuggestions((items) => items.filter((item) => item.id !== suggestion.id));
      setMemoryDrafts((drafts) => ({ ...drafts, [result.memory.id]: result.memory.content }));
      setMemoryNotice("Suggestion approved and saved.");
    } catch (error) {
      setMemoryError(error instanceof Error ? error.message : "Could not approve this suggestion.");
    } finally { setMemoryBusy(false); }
  }

  async function dismissSuggestion(id: number) {
    setMemoryBusy(true); setMemoryError(""); setMemoryNotice("");
    try {
      await request(`/api/memory/suggestions/${id}/`, { method: "DELETE" });
      setMemorySuggestions((items) => items.filter((item) => item.id !== id));
      setMemoryNotice("Suggestion dismissed.");
    } catch (error) {
      setMemoryError(error instanceof Error ? error.message : "Could not dismiss this suggestion.");
    } finally { setMemoryBusy(false); }
  }

  async function sendMessage(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const content = draft.trim();
    if (!content || requestInFlight.current) return;
    requestInFlight.current = true;
    setIsLoading(true);
    setChatError("");
    const currentId = activeId;
    const pendingId = Date.now();
    const userMessageId = pendingId - 1;
    const isNew = !activeConversation.persisted;
    setConversations((items) => items.map((item) => item.id === currentId ? {
      ...item, messages: [...item.messages, { id: userMessageId, role: "user", content }, { id: pendingId, role: "assistant", content: "", pending: true }],
    } : item));
    setDraft("");
    try {
      const data = await request<{ reply: string; conversation_id?: number }>("/api/chat/", {
        method: "POST", body: JSON.stringify({ message: content, ...(isNew ? { persist: true } : { conversation_id: currentId }) }),
      });
      if (isNew && data.conversation_id) {
        const title = content.length > 80 ? `${content.slice(0, 77).trimEnd()}...` : content;
        setConversations((items) => [{ id: data.conversation_id!, title, persisted: true, messages: [
          { id: userMessageId, role: "user", content }, { id: pendingId, role: "assistant", content: data.reply },
        ] }, ...items.filter((item) => item.id !== currentId)]);
        setActiveId(data.conversation_id);
      } else {
        setConversations((items) => items.map((item) => item.id === currentId ? {
          ...item, messages: item.messages.map((message) => message.id === pendingId ? { ...message, content: data.reply, pending: false } : message),
        } : item));
      }
    } catch (error) {
      const message = error instanceof Error ? error.message : "Could not reach Harsh AI. Check that the backend is running.";
      setChatError(message);
      setConversations((items) => items.map((item) => item.id === currentId ? {
        ...item, messages: item.messages.map((entry) => entry.id === pendingId ? { ...entry, content: message, pending: false, error: true } : entry),
      } : item));
      if (/session|credentials/i.test(message)) setUser(null);
    } finally {
      requestInFlight.current = false;
      setIsLoading(false);
    }
  }

  if (checkingSession) return <main className="screen-loader"><BrandMark/><span>Preparing your workspace</span></main>;
  if (!user) return (
    <main className="auth-screen">
      <div className="auth-orbit auth-orbit-one"/><div className="auth-orbit auth-orbit-two"/>
      <section className="auth-brand-panel">
        <a className="brand auth-brand" href="#"><BrandMark/><span>Harsh AI</span></a>
        <div className="brand-message"><span className="eyebrow">THINK CLEARER. BUILD FASTER.</span><h1>Give your ideas<br/>room to <em>become.</em></h1><p>A focused AI workspace for the questions, plans, and projects that move you forward.</p></div>
        <div className="brand-foot"><span className="brand-pulse"/> A thoughtful space for ambitious work</div>
      </section>
      <section className="auth-card-wrap">
        <form className="auth-card" onSubmit={submitAuth} noValidate>
          <div className="auth-card-brand"><BrandMark/><span>Harsh AI</span></div>
          <span className="auth-kicker">YOUR WORKSPACE AWAITS</span>
          <h2>{authMode === "login" ? "Welcome back" : "Create your account"}</h2>
          <p className="auth-subtitle">{authMode === "login" ? "Sign in to pick up where your ideas left off." : "Start building a clearer way to think and create."}</p>
          {authSuccess && <div className="notice success" role="status">{authSuccess}</div>}
          {authError && <div className="notice error" role="alert">{authError}</div>}
          <label className="field-label" htmlFor="email">Email address</label>
          <input id="email" className="auth-input" type="email" autoComplete="email" value={email} onChange={(event) => setEmail(event.target.value)} placeholder="you@example.com" required/>
          <div className="password-heading"><label className="field-label" htmlFor="password">Password</label>{authMode === "signup" && <span>8 characters minimum</span>}</div>
          <div className="password-wrap"><input id="password" className="auth-input" type={showPassword ? "text" : "password"} autoComplete={authMode === "login" ? "current-password" : "new-password"} value={password} onChange={(event) => setPassword(event.target.value)} placeholder="Enter your password" required/><button type="button" className="password-toggle" onClick={() => setShowPassword((value) => !value)} aria-label={showPassword ? "Hide password" : "Show password"}>{showPassword ? "Hide" : "Show"}</button></div>
          <button className="auth-submit" type="submit" disabled={authBusy}>{authBusy ? <><span className="button-spinner"/> {authMode === "login" ? "Signing in…" : "Creating account…"}</> : authMode === "login" ? "Sign in" : "Create account"}<span aria-hidden="true">↗</span></button>
          <p className="auth-switch">{authMode === "login" ? "New to Harsh AI?" : "Already have an account?"}<button type="button" onClick={() => { setAuthMode(authMode === "login" ? "signup" : "login"); setAuthError(""); setAuthSuccess(""); }}>{authMode === "login" ? "Create an account" : "Sign in"}</button></p>
          <p className="auth-privacy">Your conversations are private to your account.</p>
        </form>
      </section>

    </main>
  );

  return (
    <main className={`workspace-shell ${sidebarOpen ? "sidebar-open" : ""} ${sidebarCollapsed ? "sidebar-collapsed" : ""}`}>
      <aside className="sidebar" aria-label="Chat navigation">
        <div className="sidebar-head">
          <a className="brand" href="#" aria-label="Harsh AI home"><BrandMark/><span>Harsh AI</span></a>
          <button className="collapse-button" onClick={() => setSidebarCollapsed((value) => !value)} aria-label={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}>⇤</button>
        </div>
        <button className="new-chat-button" onClick={() => { newChat(); setActiveView("chat"); }}><span className="plus-icon">＋</span><span className="sidebar-label">New chat</span></button>
        <nav className="primary-nav" aria-label="Workspace">
          <button className={`primary-nav-item ${activeView === "chat" ? "active" : ""}`} onClick={() => { setActiveView("chat"); setSidebarOpen(false); }}><span>◫</span><span className="sidebar-label">Chat</span></button>
          <button className={`primary-nav-item ${activeView === "agent" ? "active" : ""}`} onClick={() => { setActiveView("agent"); setSidebarOpen(false); }}><span>✳</span><span className="sidebar-label">Agent</span></button>
          <button className="primary-nav-item" onClick={() => { setMemorySettingsOpen(true); void loadMemoryData(); setSidebarOpen(false); }}><span>◉</span><span className="sidebar-label">Memory</span></button>
          <button className="primary-nav-item" onClick={() => { setMemorySettingsOpen(true); void loadMemoryData(); setSidebarOpen(false); }}><span>⚙</span><span className="sidebar-label">Settings</span></button>
        </nav>
        <label className="search-box"><span aria-hidden="true">⌕</span><input aria-label="Search conversations" placeholder="Search conversations" value={search} onChange={(event) => setSearch(event.target.value)}/></label>
        <div className="section-caption">Recent</div>
        <nav className="conversation-list" aria-label="Recent conversations">
          {loadingHistory && <div className="sidebar-note"><span className="mini-spinner"/> Loading conversations…</div>}
          {historyError && <div className="sidebar-error" role="alert">{historyError}<button onClick={() => void loadConversations()}>Retry</button></div>}
          {!loadingHistory && !historyError && visibleConversations.length === 0 && <div className="sidebar-note">{search ? "No matching conversations" : "Your conversations will appear here."}</div>}
          {groupedConversations.map(([group, items]) => <section className="history-group" key={group}><h3>{group}</h3>{items.map((conversation) => <div className={`conversation-row ${activeId === conversation.id ? "active" : ""}`} key={conversation.id}>
            <button className="conversation-item" onClick={() => { void selectConversation(conversation.id); setSidebarOpen(false); }} title={conversation.title}><span aria-hidden="true">◌</span><span>{conversation.title}</span></button>
            {typeof conversation.id === "number" && <button className="conversation-delete" aria-label={`Delete ${conversation.title}`} onClick={() => void deleteConversation(Number(conversation.id))}>×</button>}
          </div>)}</section>)}
        </nav>
        <div className="sidebar-bottom">
          <button className="sidebar-setting" onClick={() => setTheme(theme === "light" ? "dark" : "light")} aria-label={`Switch to ${theme === "light" ? "dark" : "light"} theme`}><span>{theme === "light" ? "◐" : "☼"}</span><span className="sidebar-label">{theme === "light" ? "Dark theme" : "Light theme"}</span></button>
          <button className="sidebar-setting" onClick={() => { setMemorySettingsOpen(true); void loadMemoryData(); }} aria-label="Open memory settings"><span>⚙</span><span className="sidebar-label">Settings & memory</span></button>
          <div className="profile-row"><span className="user-avatar">{user.email.slice(0, 1).toUpperCase()}</span><div className="profile-copy"><strong>{user.email.split("@")[0]}</strong><small>{user.email}</small></div><button className="logout-button" onClick={() => void logout()} title="Sign out" aria-label="Sign out">↗</button></div>
        </div>
      </aside>
      {sidebarOpen && <button className="sidebar-overlay" aria-label="Close chat history" onClick={() => setSidebarOpen(false)} />}
      <section className="workspace-main">
        <header className="workspace-topbar">
          <button className="mobile-menu" onClick={() => setSidebarOpen((open) => !open)} aria-label="Open chat history">☰</button>
          <button className="desktop-menu" onClick={() => setSidebarCollapsed((value) => !value)} aria-label={sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}>☰</button>
          <div className="workspace-context"><BrandMark/><strong>Harsh AI</strong><span className="context-divider">·</span><span className="current-title">{activeView === "agent" ? "Agent" : activeConversation.title}</span></div>
          <div className="topbar-actions"><button className={`view-toggle ${activeView === "agent" ? "selected" : ""}`} onClick={() => setActiveView(activeView === "chat" ? "agent" : "chat")}>{activeView === "chat" ? "✳ Agent" : "Chat"}</button><button className="theme-toggle" onClick={() => setTheme(theme === "light" ? "dark" : "light")} aria-label={`Switch to ${theme === "light" ? "dark" : "light"} theme`}>{theme === "light" ? "◐" : "☼"}</button><button className="top-avatar" onClick={() => { setMemorySettingsOpen(true); void loadMemoryData(); }} title="Settings and memory" aria-label="Settings and memory">{user.email.slice(0, 1).toUpperCase()}</button></div>
        </header>
        {activeView === "agent" ? <AgentWorkspace request={request}/> : <><div className={`chat-stage ${activeConversation.messages.length ? "has-messages" : ""}`}>
          {loadingConversation ? <div className="chat-loading"><span className="large-spinner"/><p>Opening conversation…</p></div> : activeConversation.messages.length === 0 ? <section className="welcome-state"><div className="welcome-mark"><BrandMark/></div><span className="welcome-eyebrow">YOUR AI WORKSPACE</span><h1>What can I help you with?</h1><p>Bring a question, a fresh idea, or a challenge you want to think through.</p><div className="prompt-grid"><button onClick={() => setDraft("Explain a complex idea in simple terms")}><span>✳</span><span><strong>Learn something new</strong><small>Explain a complex idea clearly</small></span></button><button onClick={() => setDraft("Help me create a practical plan for...")}><span>↗</span><span><strong>Plan a project</strong><small>Turn an idea into next steps</small></span></button><button onClick={() => setDraft("Help me work through this code...")}><span>⌘</span><span><strong>Solve a problem</strong><small>Think through a tricky challenge</small></span></button></div></section> : <div className="messages" aria-live="polite">{activeConversation.messages.map((message) => <article key={message.id} className={`message message-${message.role}`}><div className="message-content">{message.role === "user" ? <div className="message-user-label">You</div> : <div className="message-meta"><span className="assistant-avatar"><BrandMark/></span><strong>Harsh AI</strong></div>}{message.pending ? <div className="typing-indicator"><i/><i/><i/><span>Thinking…</span></div> : <MarkdownMessage content={message.content}/>}{message.role === "assistant" && !message.pending && !message.error && <button className="copy-response" onClick={() => void navigator.clipboard.writeText(message.content)} aria-label="Copy response">Copy</button>}</div></article>)}<div ref={messagesEndRef}/></div>}
          {chatError && <div className="chat-error" role="alert">{chatError}</div>}
        </div>
        <div className="composer-wrap"><form className="composer" onSubmit={sendMessage}><textarea ref={composerRef} value={draft} onChange={(event) => setDraft(event.target.value)} disabled={isLoading || loadingConversation} onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); event.currentTarget.form?.requestSubmit(); } }} placeholder="Message Harsh AI" aria-label="Message Harsh AI" rows={1}/><div className="composer-toolbar"><span className="composer-hint">Shift + Enter for a new line</span><button type="submit" className="send-button" disabled={!draft.trim() || isLoading || loadingConversation} aria-label="Send message">{isLoading ? <span className="button-spinner"/> : <span>↑</span>}</button></div></form><p className="composer-disclaimer">Harsh AI can make mistakes. Check important information.</p></div></>}
      </section>
      {memorySettingsOpen && <div className="settings-backdrop" onClick={() => setMemorySettingsOpen(false)}><section className="memory-dialog" role="dialog" aria-modal="true" aria-labelledby="memory-title" onClick={(event) => event.stopPropagation()}>
        <div className="memory-dialog-head"><div><span className="auth-kicker">PERSONALIZATION</span><h2 id="memory-title">Memory settings</h2></div><button className="dialog-close" onClick={() => setMemorySettingsOpen(false)} aria-label="Close memory settings">×</button></div>
        <p className="memory-privacy">Approved memories may be sent to Google Gemini when they are relevant to your request. Memory is separate from chat history; you choose what to approve.</p>
        {memoryError && <div className="notice error" role="alert">{memoryError}</div>}{memoryNotice && <div className="notice success" role="status">{memoryNotice}</div>}
        {memoryLoading ? <div className="memory-state"><span className="large-spinner"/> Loading memory settings…</div> : <>
          <label className="memory-toggle-row"><span><strong>Use saved memories</strong><small>When off, saved memories are not retrieved or sent with chat requests.</small></span><input type="checkbox" checked={memoryEnabled} disabled={memoryBusy} onChange={(event) => void setMemoryPreference(event.target.checked)}/></label>
          <div className="memory-section-head"><h3>Saved memories</h3><span>{memories.length}</span></div>
          {memories.length === 0 ? <p className="memory-empty">No saved memories yet. Suggestions require your approval before they are saved.</p> : <div className="memory-items">{memories.map((memory) => <article className="memory-card" key={memory.id}><span className="memory-category">{memory.category}</span><textarea aria-label="Edit saved memory" value={memoryDrafts[memory.id] ?? memory.content} maxLength={1000} onChange={(event) => setMemoryDrafts((drafts) => ({ ...drafts, [memory.id]: event.target.value }))}/><div className="memory-actions"><button disabled={memoryBusy || !(memoryDrafts[memory.id] ?? memory.content).trim()} onClick={() => void saveMemory(memory)}>Save edit</button><button className="memory-danger" disabled={memoryBusy} onClick={() => void deleteMemory(memory.id)}>Delete</button></div></article>)}</div>}
          <div className="memory-section-head"><h3>Suggestions to review</h3><span>{memorySuggestions.length}</span></div>
          {memorySuggestions.length === 0 ? <p className="memory-empty">No pending suggestions. Ask Harsh AI to suggest memories from a saved conversation.</p> : <div className="memory-items">{memorySuggestions.map((suggestion) => <article className="memory-card" key={suggestion.id}><span className="memory-category">Suggested {suggestion.category}</span><textarea aria-label="Edit memory suggestion before approval" value={suggestionDrafts[suggestion.id] ?? suggestion.content} maxLength={1000} onChange={(event) => setSuggestionDrafts((drafts) => ({ ...drafts, [suggestion.id]: event.target.value }))}/><div className="memory-actions"><button disabled={memoryBusy || !(suggestionDrafts[suggestion.id] ?? suggestion.content).trim()} onClick={() => void approveSuggestion(suggestion)}>Approve & save</button><button className="memory-danger" disabled={memoryBusy} onClick={() => void dismissSuggestion(suggestion.id)}>Dismiss</button></div></article>)}</div>}
          <div className="memory-suggest-action"><button disabled={memoryBusy || typeof activeId !== "number"} onClick={() => void suggestConversationMemories()}>{memoryBusy ? "Working…" : "Suggest from this conversation"}</button>{typeof activeId !== "number" && <small>Open a saved conversation to request suggestions.</small>}</div>
        </>}
      </section></div>}
    </main>
  );
}
