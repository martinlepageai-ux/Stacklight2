import { useEffect, useState, useCallback } from "react";
import { useNavigate } from "react-router-dom";
import api, { apiError, downloadFile } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { PageHeader, Card, Spinner, EmptyState } from "@/components/Primitives";
import { BB_STATUS, BB_PRIORITY, BB_OUTCOME, fmtDate, fmtDateTime } from "@/lib/meta";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger, DialogFooter, DialogDescription } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import {
  Network, Plus, Loader2, Lock, Sparkles, Download, Settings2, Search, Key, Trash2,
  Copy, CheckCircle2, AlertOctagon, Clock, ListChecks, FileText, ServerCog,
} from "lucide-react";
import { toast } from "sonner";

export function BBStatusBadge({ status }) {
  const m = BB_STATUS[status] || BB_STATUS.open;
  return (
    <span data-testid={`bb-status-${status}`} className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${m.badge}`}>
      <span className={`h-1.5 w-1.5 rounded-full ${m.dot}`} /> {m.label}
    </span>
  );
}

export function BBPriorityBadge({ priority }) {
  const m = BB_PRIORITY[priority] || BB_PRIORITY.medium;
  return <span className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-medium ${m.badge}`}>{m.label}</span>;
}

const QUEUES = [
  { key: "all", label: "All" },
  { key: "open", label: "Open" },
  { key: "ready", label: "Ready" },
  { key: "blocked", label: "Blocked" },
  { key: "with_context", label: "With Context" },
  { key: "missing_context", label: "Missing Context" },
  { key: "missing_dod", label: "Missing DoD" },
  { key: "done", label: "Done" },
  { key: "done_missing_evidence", label: "Done · Evidence Debt" },
  { key: "sessions", label: "Sessions" },
];

export default function Blackboard() {
  const { organization, user, refresh } = useAuth();
  const enabled = !!organization?.features?.blackboard;

  if (!organization) return <Spinner />;
  if (!enabled) return <Upsell isAdmin={user?.role === "admin"} onEnabled={refresh} />;
  return <Board user={user} />;
}

/* ---------------- Upsell / gate ---------------- */
function Upsell({ isAdmin, onEnabled }) {
  const [busy, setBusy] = useState(false);
  const enable = async () => {
    setBusy(true);
    try {
      await api.post("/blackboard/entitlement", { enabled: true });
      toast.success("Blackboard enabled for your organization");
      await onEnabled();
    } catch (err) { toast.error(apiError(err)); } finally { setBusy(false); }
  };
  return (
    <div>
      <PageHeader title="Prooflight" subtitle="The proof desk for AI-assisted work — reconstruct work from instruction to proof packet." />
      <Card className="overflow-hidden">
        <div className="grid gap-0 md:grid-cols-2">
          <div className="bg-slate-950 p-8 text-white sm:p-10">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-gradient-to-r from-blue-500 to-violet-500 px-2.5 py-1 text-[11px] font-bold uppercase tracking-wide">
              <Sparkles className="h-3.5 w-3.5" /> Advanced add-on
            </span>
            <h2 className="mt-5 font-display text-2xl font-bold leading-tight">Reconstruct AI-assisted work from instruction to proof packet.</h2>
            <p className="mt-3 text-sm leading-relaxed text-slate-300">Prooflight is the proof desk inside a governed agent harness. It shows who authorized a task, what scope applied, what happened, what evidence exists, and what can be safely claimed — on an append-only, model-agnostic ledger.</p>
            <ul className="mt-6 space-y-2.5 text-sm text-slate-200">
              {["Task → session → signal → evidence reconstruction", "Definition-of-Done & verification signals", "Confidence-graded evidence & claim boundary", "Tamper-evident SHA-256 event chain", "Proof packets — in-app, PDF & JSON", "Agent write-API (X-API-Key)"].map((f) => (
                <li key={f} className="flex items-center gap-2.5"><CheckCircle2 className="h-4 w-4 text-emerald-400" /> {f}</li>
              ))}
            </ul>
            <p className="mt-6 text-[11px] font-semibold uppercase tracking-wide text-slate-400">Module 1 of the if.rook harness — proof desk · alongside if.context · if.switchboard · if.trace</p>
            <p className="mt-2 text-[11px] leading-relaxed text-slate-500">Tamper-evident where chained — not tamper-proof. Not a compliance, safety, or legal conclusion by itself.</p>
          </div>
          <div className="flex flex-col items-center justify-center p-8 text-center sm:p-10">
            <div className="flex h-14 w-14 items-center justify-center rounded-xl border border-slate-200 bg-slate-50 text-slate-400"><Lock className="h-7 w-7" strokeWidth={1.5} /></div>
            <h3 className="mt-5 font-display text-lg font-semibold text-slate-900">Prooflight is locked</h3>
            {isAdmin ? (
              <>
                <p className="mt-1.5 max-w-sm text-sm text-slate-500">Enable the Prooflight add-on for your organization to start producing proof packets.</p>
                <button data-testid="bb-enable-btn" onClick={enable} disabled={busy} className="mt-6 inline-flex items-center gap-2 rounded-md bg-blue-600 px-5 py-2.5 text-sm font-medium text-white transition-colors hover:bg-blue-700 disabled:opacity-60">
                  {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />} Enable Prooflight
                </button>
                <p className="mt-3 text-[11px] text-slate-400">No charge in this environment — toggles your org entitlement.</p>
              </>
            ) : (
              <p className="mt-1.5 max-w-sm text-sm text-slate-500">Ask an organization administrator to enable the Prooflight add-on in Settings.</p>
            )}
          </div>
        </div>
      </Card>
    </div>
  );
}

/* ---------------- Board ---------------- */
function Board({ user }) {
  const navigate = useNavigate();
  const [queue, setQueue] = useState("all");
  const [q, setQ] = useState("");
  const [tasks, setTasks] = useState(null);
  const [sessions, setSessions] = useState(null);
  const [stats, setStats] = useState(null);
  const [openNew, setOpenNew] = useState(false);
  const [openSettings, setOpenSettings] = useState(false);

  const loadStats = useCallback(() => api.get("/blackboard/stats").then((r) => setStats(r.data)).catch(() => {}), []);

  const load = useCallback(() => {
    loadStats();
    if (queue === "sessions") {
      setSessions(null);
      api.get("/blackboard/sessions").then((r) => setSessions(r.data)).catch(() => {});
    } else {
      setTasks(null);
      api.get("/blackboard/tasks", { params: { queue, q: q || undefined } }).then((r) => setTasks(r.data)).catch(() => {});
    }
  }, [queue, q, loadStats]);

  useEffect(() => { load(); }, [load]);

  const exportCsv = () => downloadFile("/blackboard/export/tasks.csv", "blackboard_tasks.csv").catch((e) => toast.error(apiError(e)));

  return (
    <div>
      <PageHeader title="Prooflight" subtitle="Proof desk for AI-assisted work — task, session, signal & evidence reconstruction.">
        <button data-testid="bb-export-csv" onClick={exportCsv} className="inline-flex items-center gap-2 rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50"><Download className="h-4 w-4" /> CSV</button>
        {user?.role === "admin" && (
          <button data-testid="bb-settings-btn" onClick={() => setOpenSettings(true)} className="inline-flex items-center gap-2 rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50"><Settings2 className="h-4 w-4" /> Settings</button>
        )}
        <Dialog open={openNew} onOpenChange={setOpenNew}>
          <DialogTrigger asChild>
            <button data-testid="bb-new-task-btn" className="inline-flex items-center gap-2 rounded-md bg-blue-600 px-3.5 py-2 text-sm font-medium text-white transition-colors hover:bg-blue-700"><Plus className="h-4 w-4" /> New Task</button>
          </DialogTrigger>
          <NewTaskDialog onCreated={(t) => { setOpenNew(false); load(); if (t?.task_id) navigate(`/blackboard/${t.task_id}`); }} />
        </Dialog>
      </PageHeader>

      {/* Stat strip */}
      <div className="mb-6 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
        <StatPill testId="bb-stat-open" icon={ListChecks} label="Open" value={stats?.open} tone="text-slate-900" />
        <StatPill testId="bb-stat-ready" icon={CheckCircle2} label="Ready" value={stats?.ready} tone="text-emerald-600" />
        <StatPill testId="bb-stat-blocked" icon={AlertOctagon} label="Blocked" value={stats?.blocked} tone="text-rose-600" />
        <StatPill testId="bb-stat-missing-dod" icon={ListChecks} label="No DoD" value={stats?.missing_dod} tone="text-amber-600" />
        <StatPill testId="bb-stat-missing-context" icon={Clock} label="No Context" value={stats?.missing_context} tone="text-amber-600" />
        <StatPill testId="bb-stat-evidence-debt" icon={FileText} label="Evidence Debt" value={stats?.done_missing_evidence} tone="text-rose-600" />
      </div>

      {/* Queue tabs */}
      <div className="mb-4 flex flex-wrap items-center gap-2">
        {QUEUES.map((qb) => (
          <button
            key={qb.key}
            data-testid={`bb-queue-${qb.key}`}
            onClick={() => setQueue(qb.key)}
            className={`rounded-full border px-3 py-1.5 text-xs font-medium transition-colors ${queue === qb.key ? "border-slate-900 bg-slate-900 text-white" : "border-slate-200 bg-white text-slate-600 hover:bg-slate-50"}`}
          >
            {qb.label}
          </button>
        ))}
      </div>

      {queue !== "sessions" && (
        <div className="relative mb-4 max-w-md">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <Input data-testid="bb-search" value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search tasks by title, id, owner…" className="pl-9" />
        </div>
      )}

      {queue === "sessions"
        ? <SessionsView sessions={sessions} onChange={load} navigate={navigate} />
        : <TaskTable tasks={tasks} navigate={navigate} onNew={() => setOpenNew(true)} />}

      <Dialog open={openSettings} onOpenChange={setOpenSettings}>
        <DialogContent className="sm:max-w-2xl">
          <SettingsPanel />
        </DialogContent>
      </Dialog>
    </div>
  );
}

function StatPill({ icon: Icon, label, value, tone, testId }) {
  return (
    <Card className="p-4">
      <div className="flex items-center justify-between">
        <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">{label}</p>
        <Icon className="h-4 w-4 text-slate-300" />
      </div>
      <p data-testid={testId} className={`mt-1.5 font-mono-data text-2xl font-semibold ${tone}`}>{value ?? "—"}</p>
    </Card>
  );
}

/* ---------------- Task table ---------------- */
function TaskTable({ tasks, navigate, onNew }) {
  if (!tasks) return <Spinner />;
  if (tasks.length === 0)
    return <EmptyState icon={Network} title="No tasks in this queue" desc="Create a coordination task to start an append-only evidence trail — acceptance criteria, checkpoints, signals, and a sealed closeout." action="New Task" onClick={onNew} testId="bb-empty-new" />;
  return (
    <Card className="overflow-hidden">
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="border-b border-slate-200 bg-slate-50/60 text-left">
              {["Task", "Status", "Priority", "Owner", "DoD", "Checkpts", "Signals", "Updated"].map((h) => (
                <th key={h} className="px-4 py-3 text-xs font-semibold uppercase tracking-wide text-slate-500">{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {tasks.map((t) => {
              const c = t.counts || {};
              const f = t.flags || {};
              return (
                <tr key={t.task_id} data-testid={`bb-task-row-${t.task_id}`} onClick={() => navigate(`/blackboard/${t.task_id}`)} className="cursor-pointer border-b border-slate-100 transition-colors hover:bg-slate-50 last:border-0">
                  <td className="px-4 py-3">
                    <div className="flex items-center gap-2">
                      <span className="font-mono-data text-xs text-blue-600">{t.task_id}</span>
                      {f.missing_dod && <span title="Missing definition of done" className="rounded bg-amber-100 px-1 text-[9px] font-semibold uppercase text-amber-700">DoD</span>}
                      {f.missing_context && <span title="Missing context" className="rounded bg-amber-100 px-1 text-[9px] font-semibold uppercase text-amber-700">Ctx</span>}
                      {f.missing_evidence && <span title="Done without evidence" className="rounded bg-rose-100 px-1 text-[9px] font-semibold uppercase text-rose-700">Evd</span>}
                    </div>
                    <p className="mt-0.5 max-w-md truncate font-medium text-slate-900">{t.title}</p>
                  </td>
                  <td className="px-4 py-3"><BBStatusBadge status={t.status} /></td>
                  <td className="px-4 py-3"><BBPriorityBadge priority={t.priority} /></td>
                  <td className="px-4 py-3 text-slate-600">{t.owner_label || <span className="text-slate-300">—</span>}</td>
                  <td className="px-4 py-3 font-mono-data text-xs text-slate-500">{(c.acceptance_done ?? 0)}/{(c.acceptance ?? 0)}</td>
                  <td className="px-4 py-3 font-mono-data text-xs text-slate-500">{c.checkpoints ?? 0}{c.traps ? <span className="ml-1 text-rose-500">·{c.traps}⚠</span> : null}</td>
                  <td className="px-4 py-3 font-mono-data text-xs">{c.open_signals ? <span className="text-rose-600">{c.open_signals} open</span> : <span className="text-slate-400">{c.signals ?? 0}</span>}</td>
                  <td className="px-4 py-3 font-mono-data text-xs text-slate-500">{fmtDate(t.updated_at)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

/* ---------------- Sessions ---------------- */
function SessionsView({ sessions, onChange, navigate }) {
  const [open, setOpen] = useState(false);
  const create = async (label, agent) => {
    try { await api.post("/blackboard/sessions", { label, agent }); toast.success("Session started"); setOpen(false); onChange(); }
    catch (e) { toast.error(apiError(e)); }
  };
  const end = async (id) => {
    try { await api.post(`/blackboard/sessions/${id}/end`); onChange(); } catch (e) { toast.error(apiError(e)); }
  };
  if (!sessions) return <Spinner />;
  return (
    <div>
      <div className="mb-4">
        <Dialog open={open} onOpenChange={setOpen}>
          <DialogTrigger asChild>
            <button data-testid="bb-new-session-btn" className="inline-flex items-center gap-2 rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"><Plus className="h-4 w-4" /> Start session</button>
          </DialogTrigger>
          <SessionForm onCreate={create} />
        </Dialog>
      </div>
      {sessions.length === 0 ? (
        <EmptyState icon={ServerCog} title="No work sessions yet" desc="A session binds an agent identity to the tasks worked during a stretch of work — the task↔session join surface." />
      ) : (
        <Card className="overflow-hidden">
          <table className="w-full text-sm">
            <thead><tr className="border-b border-slate-200 bg-slate-50/60 text-left">{["Session", "Agent", "Status", "Tasks", "Started", "Activity", ""].map((h) => <th key={h} className="px-4 py-3 text-xs font-semibold uppercase tracking-wide text-slate-500">{h}</th>)}</tr></thead>
            <tbody>
              {sessions.map((s) => (
                <tr key={s.session_id} className="border-b border-slate-100 last:border-0">
                  <td className="px-4 py-3 font-medium text-slate-900">{s.label}</td>
                  <td className="px-4 py-3 text-slate-600">{s.agent}</td>
                  <td className="px-4 py-3">{s.status === "active" ? <span className="inline-flex items-center gap-1.5 text-xs font-medium text-emerald-600"><span className="h-1.5 w-1.5 rounded-full bg-emerald-500" /> active</span> : <span className="text-xs text-slate-400">ended</span>}</td>
                  <td className="px-4 py-3">
                    {(s.task_ids || []).length === 0 ? <span className="text-slate-300">—</span> : (
                      <div className="flex flex-wrap gap-1">
                        {(s.task_ids || []).map((tid) => <button key={tid} onClick={() => navigate(`/blackboard/${tid}`)} className="rounded bg-blue-50 px-1.5 py-0.5 font-mono-data text-[11px] text-blue-700 hover:bg-blue-100">{tid}</button>)}
                      </div>
                    )}
                  </td>
                  <td className="px-4 py-3 font-mono-data text-xs text-slate-500">{fmtDateTime(s.started_at)}</td>
                  <td className="px-4 py-3 font-mono-data text-xs text-slate-500">{fmtDateTime(s.last_activity)}</td>
                  <td className="px-4 py-3 text-right">{s.status === "active" && <button data-testid={`bb-end-session-${s.session_id}`} onClick={() => end(s.session_id)} className="text-xs font-medium text-slate-500 hover:text-rose-600">End</button>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  );
}

function SessionForm({ onCreate }) {
  const [label, setLabel] = useState("");
  const [agent, setAgent] = useState("");
  return (
    <DialogContent className="sm:max-w-md">
      <DialogHeader><DialogTitle>Start a work session</DialogTitle></DialogHeader>
      <div className="space-y-3">
        <Input data-testid="bb-session-label" value={label} onChange={(e) => setLabel(e.target.value)} placeholder="Session label (optional)" />
        <Input data-testid="bb-session-agent" value={agent} onChange={(e) => setAgent(e.target.value)} placeholder="Agent / operator identity (optional)" />
      </div>
      <DialogFooter>
        <button data-testid="bb-session-submit" onClick={() => onCreate(label, agent)} className="rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700">Start session</button>
      </DialogFooter>
    </DialogContent>
  );
}

/* ---------------- New Task dialog ---------------- */
function NewTaskDialog({ onCreated }) {
  const [form, setForm] = useState({ title: "", description: "", priority: "medium", owner_label: "", intent: "", acceptance: "", linked_tool_id: "none", linked_incident_id: "none" });
  const [tools, setTools] = useState([]);
  const [incidents, setIncidents] = useState([]);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    api.get("/tools").then((r) => setTools(r.data)).catch(() => {});
    api.get("/incidents").then((r) => setIncidents(r.data)).catch(() => {});
  }, []);
  const submit = async () => {
    setBusy(true);
    try {
      const payload = {
        title: form.title, description: form.description, priority: form.priority,
        owner_label: form.owner_label, intent: form.intent,
        acceptance_criteria: form.acceptance.split("\n").map((s) => s.trim()).filter(Boolean),
        linked_tool_id: form.linked_tool_id === "none" ? null : form.linked_tool_id,
        linked_incident_id: form.linked_incident_id === "none" ? null : form.linked_incident_id,
      };
      const { data } = await api.post("/blackboard/tasks", payload);
      toast.success(`Task ${data.task_id} created`);
      onCreated(data);
    } catch (err) { toast.error(apiError(err)); } finally { setBusy(false); }
  };
  return (
    <DialogContent className="sm:max-w-lg">
      <DialogHeader>
        <DialogTitle>New coordination task</DialogTitle>
        <DialogDescription>Creates an append-only task record. State and evidence are tracked from here.</DialogDescription>
      </DialogHeader>
      <div className="max-h-[60vh] space-y-3 overflow-y-auto pr-1">
        <Input data-testid="bb-task-title" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} placeholder="Task title *" />
        <Textarea data-testid="bb-task-desc" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} rows={2} placeholder="Description (what & why)" />
        <div className="grid grid-cols-2 gap-3">
          <Select value={form.priority} onValueChange={(v) => setForm({ ...form, priority: v })}>
            <SelectTrigger data-testid="bb-task-priority"><SelectValue /></SelectTrigger>
            <SelectContent>{["low", "medium", "high", "critical"].map((p) => <SelectItem key={p} value={p}>{BB_PRIORITY[p].label}</SelectItem>)}</SelectContent>
          </Select>
          <Input data-testid="bb-task-owner" value={form.owner_label} onChange={(e) => setForm({ ...form, owner_label: e.target.value })} placeholder="Owner / agent" />
        </div>
        <Textarea data-testid="bb-task-intent" value={form.intent} onChange={(e) => setForm({ ...form, intent: e.target.value })} rows={2} placeholder="Intent — what is this work meant to achieve?" />
        <div>
          <label className="mb-1 block text-xs font-medium text-slate-500">Acceptance criteria (Definition of Done) — one per line</label>
          <Textarea data-testid="bb-task-acceptance" value={form.acceptance} onChange={(e) => setForm({ ...form, acceptance: e.target.value })} rows={3} placeholder={"e.g.\nTests pass on CI\nReviewer sign-off recorded"} />
        </div>
        <div className="grid grid-cols-2 gap-3">
          <Select value={form.linked_tool_id} onValueChange={(v) => setForm({ ...form, linked_tool_id: v })}>
            <SelectTrigger data-testid="bb-task-tool"><SelectValue placeholder="Link tool" /></SelectTrigger>
            <SelectContent>
              <SelectItem value="none">No linked tool</SelectItem>
              {tools.map((t) => <SelectItem key={t.tool_id} value={t.tool_id}>{t.name}</SelectItem>)}
            </SelectContent>
          </Select>
          <Select value={form.linked_incident_id} onValueChange={(v) => setForm({ ...form, linked_incident_id: v })}>
            <SelectTrigger data-testid="bb-task-incident"><SelectValue placeholder="Link incident" /></SelectTrigger>
            <SelectContent>
              <SelectItem value="none">No linked incident</SelectItem>
              {incidents.map((i) => <SelectItem key={i.incident_id} value={i.incident_id}>{i.title}</SelectItem>)}
            </SelectContent>
          </Select>
        </div>
      </div>
      <DialogFooter>
        <button data-testid="bb-task-submit" disabled={busy || !form.title.trim()} onClick={submit} className="inline-flex items-center gap-2 rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-60">
          {busy && <Loader2 className="h-4 w-4 animate-spin" />} Create task
        </button>
      </DialogFooter>
    </DialogContent>
  );
}

/* ---------------- Settings (entitlement + API keys) ---------------- */
function SettingsPanel() {
  const { refresh } = useAuth();
  const [keys, setKeys] = useState(null);
  const [name, setName] = useState("");
  const [created, setCreated] = useState(null);
  const [busy, setBusy] = useState(false);
  const backend = process.env.REACT_APP_BACKEND_URL;

  const load = useCallback(() => api.get("/blackboard/api-keys").then((r) => setKeys(r.data)).catch(() => {}), []);
  useEffect(() => { load(); }, [load]);

  const create = async () => {
    setBusy(true);
    try { const { data } = await api.post("/blackboard/api-keys", { name: name || "Agent key" }); setCreated(data); setName(""); load(); }
    catch (e) { toast.error(apiError(e)); } finally { setBusy(false); }
  };
  const revoke = async (id) => {
    try { await api.delete(`/blackboard/api-keys/${id}`); load(); toast.success("Key revoked"); } catch (e) { toast.error(apiError(e)); }
  };
  const disable = async () => {
    try { await api.post("/blackboard/entitlement", { enabled: false }); toast.success("Blackboard disabled"); await refresh(); }
    catch (e) { toast.error(apiError(e)); }
  };

  return (
    <>
      <DialogHeader>
        <DialogTitle className="flex items-center gap-2"><Key className="h-5 w-5 text-blue-600" /> Prooflight settings</DialogTitle>
        <DialogDescription>Manage agent write-API keys and the org entitlement.</DialogDescription>
      </DialogHeader>
      <div className="max-h-[65vh] space-y-5 overflow-y-auto pr-1">
        <div className="rounded-md border border-slate-200 p-4">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Agent write-API</p>
          <p className="mt-1 text-xs text-slate-500">Agents post task evidence using an <code className="rounded bg-slate-100 px-1">X-API-Key</code> header — no user login required.</p>
          <div className="mt-3 flex items-center gap-2">
            <Input data-testid="bb-key-name" value={name} onChange={(e) => setName(e.target.value)} placeholder="Key name (e.g. ci-agent)" className="h-9" />
            <button data-testid="bb-create-key" onClick={create} disabled={busy} className="inline-flex shrink-0 items-center gap-1.5 rounded-md bg-blue-600 px-3 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-60"><Plus className="h-4 w-4" /> Create</button>
          </div>

          {created && (
            <div className="mt-3 rounded-md border border-emerald-200 bg-emerald-50 p-3">
              <p className="text-xs font-medium text-emerald-800">Copy this key now — it is shown only once.</p>
              <div className="mt-1.5 flex items-center gap-2">
                <code data-testid="bb-new-key-value" className="flex-1 break-all rounded bg-white px-2 py-1.5 font-mono-data text-xs text-slate-700">{created.key}</code>
                <button onClick={() => { navigator.clipboard?.writeText(created.key); toast.success("Copied"); }} className="rounded-md border border-slate-300 bg-white p-2 hover:bg-slate-50"><Copy className="h-4 w-4 text-slate-500" /></button>
              </div>
            </div>
          )}

          <div className="mt-3 space-y-1.5">
            {keys === null ? <p className="text-xs text-slate-400">Loading…</p> : keys.length === 0 ? <p className="text-xs text-slate-400">No keys yet.</p> : keys.map((k) => (
              <div key={k.key_id} className="flex items-center justify-between rounded border border-slate-100 bg-slate-50 px-3 py-2">
                <div>
                  <p className="text-sm font-medium text-slate-800">{k.name}</p>
                  <p className="font-mono-data text-[11px] text-slate-400">{k.prefix}••• · {k.last_used_at ? `used ${fmtDateTime(k.last_used_at)}` : "never used"}</p>
                </div>
                <button data-testid={`bb-revoke-${k.key_id}`} onClick={() => revoke(k.key_id)} className="rounded p-1.5 text-slate-400 hover:bg-rose-50 hover:text-rose-600"><Trash2 className="h-4 w-4" /></button>
              </div>
            ))}
          </div>

          <details className="mt-3">
            <summary className="cursor-pointer text-xs font-medium text-blue-600">Show example agent request</summary>
            <pre className="mt-2 overflow-x-auto rounded-md bg-slate-950 p-3 text-[11px] leading-relaxed text-slate-200">{`curl -X POST "${backend}/api/blackboard/ingest/tasks" \\
  -H "X-API-Key: <your-key>" \\
  -H "Content-Type: application/json" \\
  -d '{"title":"Nightly eval run","agent":"botA","acceptance_criteria":["all suites green"]}'`}</pre>
          </details>
        </div>

        <div className="flex items-center justify-between rounded-md border border-slate-200 p-4">
          <div>
            <p className="text-sm font-medium text-slate-800">Entitlement</p>
            <p className="text-xs text-slate-500">Prooflight is enabled for this organization.</p>
          </div>
          <button data-testid="bb-disable-btn" onClick={disable} className="rounded-md border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50">Disable</button>
        </div>
      </div>
    </>
  );
}
