import { useEffect, useState, useCallback } from "react";
import { useParams, useNavigate, Link } from "react-router-dom";
import api, { apiError } from "@/lib/api";
import { Card, Spinner } from "@/components/Primitives";
import { BBStatusBadge, BBPriorityBadge } from "@/pages/Blackboard";
import {
  BB_STATUS, BB_OUTCOME, BB_CHECKPOINT, BB_SIGNAL, BB_CONFIDENCE, BB_CLAIM, fmtDateTime,
} from "@/lib/meta";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Checkbox } from "@/components/ui/checkbox";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import {
  ArrowLeft, Loader2, Plus, Download, ShieldCheck, Hash, Link2, AlertTriangle,
  Flag, History, ListChecks, Target, Trophy, Trash2, Check, Paperclip, Database,
  PackageCheck, ShieldQuestion, FileText, FileJson,
} from "lucide-react";
import { toast } from "sonner";

export default function BlackboardTask() {
  const { taskId } = useParams();
  const navigate = useNavigate();
  const [task, setTask] = useState(null);
  const [notFound, setNotFound] = useState(false);
  const [packetOpen, setPacketOpen] = useState(false);

  const load = useCallback(() => {
    api.get(`/blackboard/tasks/${taskId}`)
      .then((r) => setTask(r.data))
      .catch((e) => { if (e?.response?.status === 404) setNotFound(true); else toast.error(apiError(e)); });
  }, [taskId]);

  useEffect(() => { load(); }, [load]);

  if (notFound) return (
    <div className="py-20 text-center">
      <p className="text-slate-500">Task not found.</p>
      <Link to="/blackboard" className="mt-3 inline-block text-sm font-medium text-blue-600">← Back to Blackboard</Link>
    </div>
  );
  if (!task) return <Spinner />;

  const closeout = task.closeout;

  return (
    <div>
      <button onClick={() => navigate("/blackboard")} className="mb-4 inline-flex items-center gap-1.5 text-sm font-medium text-slate-500 hover:text-slate-800"><ArrowLeft className="h-4 w-4" /> Blackboard</button>

      <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <div className="flex items-center gap-2">
            <span className="font-mono-data text-sm font-semibold text-blue-600">{task.task_id}</span>
            <BBStatusBadge status={task.status} />
            <BBPriorityBadge priority={task.priority} />
          </div>
          <h1 className="mt-1.5 font-display text-2xl font-bold tracking-tight text-slate-900">{task.title}</h1>
          {task.description && <p className="mt-1 max-w-2xl text-sm text-slate-500">{task.description}</p>}
          <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-slate-400">
            <span>Owner: <span className="text-slate-600">{task.owner_label || "—"}</span></span>
            <span>Created {fmtDateTime(task.created_at)} by {task.created_by?.name} {task.created_by?.type === "agent" && <span className="rounded bg-violet-100 px-1 text-[9px] font-semibold uppercase text-violet-700">agent</span>}</span>
            {task.linked_tool_id && <Link to={`/tools/${task.linked_tool_id}`} className="inline-flex items-center gap-1 text-blue-600 hover:underline"><Link2 className="h-3 w-3" /> {task.linked_tool_name || "tool"}</Link>}
            {task.linked_incident_id && <span className="inline-flex items-center gap-1 text-slate-500"><AlertTriangle className="h-3 w-3" /> {task.linked_incident_title || "incident"}</span>}
          </div>
        </div>
        <div className="flex items-center gap-2">
          <StatusControl task={task} onChange={load} />
          <button data-testid="bb-proof-packet-btn" onClick={() => setPacketOpen(true)} className="inline-flex items-center gap-2 rounded-md bg-slate-900 px-3.5 py-2 text-sm font-medium text-white transition-colors hover:bg-slate-800"><PackageCheck className="h-4 w-4" /> Proof Packet</button>
        </div>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-6 lg:col-span-2">
          <IntentResult task={task} />
          <Acceptance task={task} onChange={load} />
          <Checkpoints task={task} onChange={load} />
          <Signals task={task} onChange={load} />
          <Artifacts task={task} onChange={load} />
          {closeout ? <CloseoutView closeout={closeout} /> : <CloseoutForm task={task} onChange={load} />}
          <ClaimBoundary task={task} onChange={load} />
        </div>
        <div className="space-y-6">
          <SessionBind task={task} onChange={load} />
          <EventLog events={task.events || []} />
        </div>
      </div>
      <ProofPacketDialog taskId={task.task_id} open={packetOpen} onOpenChange={setPacketOpen} onOverride={load} />
    </div>
  );
}

function SectionCard({ title, icon: Icon, action, children, testId }) {
  return (
    <Card className="overflow-hidden" >
      <div className="flex items-center justify-between border-b border-slate-100 px-5 py-3">
        <h2 className="flex items-center gap-2 text-sm font-semibold text-slate-800"><Icon className="h-4 w-4 text-slate-400" /> {title}</h2>
        {action}
      </div>
      <div data-testid={testId} className="p-5">{children}</div>
    </Card>
  );
}

function StatusControl({ task, onChange }) {
  const [busy, setBusy] = useState(false);
  const change = async (status) => {
    if (status === task.status) return;
    setBusy(true);
    try { await api.patch(`/blackboard/tasks/${task.task_id}/status`, { status }); toast.success("Status updated"); onChange(); }
    catch (e) { toast.error(apiError(e)); } finally { setBusy(false); }
  };
  return (
    <Select value={task.status} onValueChange={change} disabled={busy}>
      <SelectTrigger data-testid="bb-status-control" className="w-40"><SelectValue /></SelectTrigger>
      <SelectContent>{Object.keys(BB_STATUS).map((s) => <SelectItem key={s} value={s}>{BB_STATUS[s].label}</SelectItem>)}</SelectContent>
    </Select>
  );
}

function IntentResult({ task }) {
  return (
    <SectionCard title="Intent vs. Result" icon={Target} testId="bb-intent-result">
      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">Intent</p>
          <p className="mt-1 whitespace-pre-wrap text-sm text-slate-700">{task.intent || <span className="text-slate-300">Not stated</span>}</p>
        </div>
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">Result</p>
          <p className="mt-1 whitespace-pre-wrap text-sm text-slate-700">{task.result || <span className="text-slate-300">Pending closeout</span>}</p>
        </div>
      </div>
    </SectionCard>
  );
}

/* ---------------- Acceptance criteria (DoD) ---------------- */
function Acceptance({ task, onChange }) {
  const [adding, setAdding] = useState("");
  const [busy, setBusy] = useState(false);
  const list = task.acceptance_criteria || [];

  const save = async (criteria) => {
    setBusy(true);
    try { await api.put(`/blackboard/tasks/${task.task_id}/acceptance`, { criteria }); onChange(); }
    catch (e) { toast.error(apiError(e)); } finally { setBusy(false); }
  };
  const toggle = (id) => save(list.map((c) => c.id === id ? { ...c, done: !c.done } : c));
  const remove = (id) => save(list.filter((c) => c.id !== id));
  const add = () => { if (!adding.trim()) return; save([...list, { text: adding.trim(), done: false }]); setAdding(""); };

  const done = list.filter((c) => c.done).length;
  return (
    <SectionCard title="Acceptance Criteria (Definition of Done)" icon={ListChecks} testId="bb-acceptance"
      action={<span className="font-mono-data text-xs text-slate-400">{done}/{list.length}</span>}>
      {list.length === 0 && <p className="mb-3 rounded-md bg-amber-50 px-3 py-2 text-xs text-amber-700">No acceptance criteria — this task is in the “missing DoD” debt queue.</p>}
      <ul className="space-y-2">
        {list.map((c) => (
          <li key={c.id} className="group flex items-center gap-2.5">
            <Checkbox data-testid={`bb-dod-${c.id}`} checked={c.done} onCheckedChange={() => toggle(c.id)} disabled={busy} />
            <span className={`flex-1 text-sm ${c.done ? "text-slate-400 line-through" : "text-slate-700"}`}>{c.text}</span>
            <button onClick={() => remove(c.id)} className="text-slate-300 opacity-0 transition-opacity hover:text-rose-500 group-hover:opacity-100"><Trash2 className="h-3.5 w-3.5" /></button>
          </li>
        ))}
      </ul>
      <div className="mt-3 flex items-center gap-2">
        <Input data-testid="bb-dod-input" value={adding} onChange={(e) => setAdding(e.target.value)} onKeyDown={(e) => e.key === "Enter" && add()} placeholder="Add a falsifiable done condition…" className="h-9" />
        <button data-testid="bb-dod-add" onClick={add} disabled={busy || !adding.trim()} className="inline-flex shrink-0 items-center gap-1 rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60"><Plus className="h-4 w-4" /> Add</button>
      </div>
    </SectionCard>
  );
}

/* ---------------- Checkpoints ---------------- */
function Checkpoints({ task, onChange }) {
  const [type, setType] = useState("progress");
  const [body, setBody] = useState("");
  const [busy, setBusy] = useState(false);
  const list = task.checkpoints || [];
  const add = async () => {
    if (!body.trim()) return;
    setBusy(true);
    try { await api.post(`/blackboard/tasks/${task.task_id}/checkpoints`, { type, body: body.trim() }); setBody(""); toast.success("Checkpoint recorded"); onChange(); }
    catch (e) { toast.error(apiError(e)); } finally { setBusy(false); }
  };
  return (
    <SectionCard title="Checkpoints" icon={History} testId="bb-checkpoints">
      {list.length === 0 ? <p className="mb-3 rounded-md bg-amber-50 px-3 py-2 text-xs text-amber-700">No checkpoints yet — open tasks without context are flagged as context debt.</p> : (
        <ol className="mb-4 space-y-3 border-l border-slate-200 pl-4">
          {list.map((c) => {
            const m = BB_CHECKPOINT[c.type] || BB_CHECKPOINT.progress;
            return (
              <li key={c.id} className="relative">
                <span className={`absolute -left-[22px] top-0.5 flex h-3.5 w-3.5 items-center justify-center rounded-full ring-2 ${m.ring}`} />
                <div className="flex items-center gap-2">
                  <span className={`text-[11px] font-semibold uppercase tracking-wide ${m.color}`}>{m.label}</span>
                  <span className="text-[11px] text-slate-400">{fmtDateTime(c.ts)} · {c.actor?.name}</span>
                </div>
                <p className="mt-0.5 whitespace-pre-wrap text-sm text-slate-700">{c.body}</p>
              </li>
            );
          })}
        </ol>
      )}
      <div className="space-y-2 rounded-md border border-slate-100 bg-slate-50 p-3">
        <div className="flex items-center gap-2">
          <Select value={type} onValueChange={setType}>
            <SelectTrigger data-testid="bb-checkpoint-type" className="h-9 w-44 bg-white"><SelectValue /></SelectTrigger>
            <SelectContent>{Object.keys(BB_CHECKPOINT).map((k) => <SelectItem key={k} value={k}>{BB_CHECKPOINT[k].label}</SelectItem>)}</SelectContent>
          </Select>
          <button data-testid="bb-checkpoint-add" onClick={add} disabled={busy || !body.trim()} className="ml-auto inline-flex items-center gap-1 rounded-md bg-blue-600 px-3 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-60">{busy && <Loader2 className="h-4 w-4 animate-spin" />} Record</button>
        </div>
        <Textarea data-testid="bb-checkpoint-body" value={body} onChange={(e) => setBody(e.target.value)} rows={2} placeholder="Checkpoint detail — progress, last-verified state, next step, a trap to carry forward…" className="bg-white" />
      </div>
    </SectionCard>
  );
}

/* ---------------- Signals ---------------- */
function Signals({ task, onChange }) {
  const [type, setType] = useState("blocker");
  const [body, setBody] = useState("");
  const [busy, setBusy] = useState(false);
  const list = task.signals || [];
  const add = async () => {
    if (!body.trim()) return;
    setBusy(true);
    try { await api.post(`/blackboard/tasks/${task.task_id}/signals`, { type, body: body.trim() }); setBody(""); toast.success("Signal raised"); onChange(); }
    catch (e) { toast.error(apiError(e)); } finally { setBusy(false); }
  };
  const resolve = async (sid) => {
    try { await api.patch(`/blackboard/tasks/${task.task_id}/signals/${sid}`, { resolution: "resolved" }); onChange(); }
    catch (e) { toast.error(apiError(e)); }
  };
  return (
    <SectionCard title="Signals" icon={Flag} testId="bb-signals">
      <div className="mb-4 space-y-2">
        {list.length === 0 && <p className="text-sm text-slate-400">No signals raised.</p>}
        {list.map((s) => {
          const m = BB_SIGNAL[s.type] || BB_SIGNAL.note;
          return (
            <div key={s.id} className="flex items-start justify-between gap-3 rounded-md border border-slate-100 px-3 py-2">
              <div className="flex-1">
                <div className="flex items-center gap-2">
                  <span className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-medium ${m.badge}`}>{m.label}</span>
                  {s.status === "resolved" ? <span className="inline-flex items-center gap-1 text-[11px] text-emerald-600"><Check className="h-3 w-3" /> resolved</span> : <span className="text-[11px] font-medium text-rose-600">open</span>}
                  <span className="text-[11px] text-slate-400">{fmtDateTime(s.ts)} · {s.actor?.name}</span>
                </div>
                <p className="mt-0.5 whitespace-pre-wrap text-sm text-slate-700">{s.body}</p>
              </div>
              {s.status !== "resolved" && <button data-testid={`bb-resolve-${s.id}`} onClick={() => resolve(s.id)} className="shrink-0 rounded border border-slate-200 px-2 py-1 text-[11px] font-medium text-slate-600 hover:bg-slate-50">Resolve</button>}
            </div>
          );
        })}
      </div>
      <div className="space-y-2 rounded-md border border-slate-100 bg-slate-50 p-3">
        <div className="flex items-center gap-2">
          <Select value={type} onValueChange={setType}>
            <SelectTrigger data-testid="bb-signal-type" className="h-9 w-44 bg-white"><SelectValue /></SelectTrigger>
            <SelectContent>{Object.keys(BB_SIGNAL).map((k) => <SelectItem key={k} value={k}>{BB_SIGNAL[k].label}</SelectItem>)}</SelectContent>
          </Select>
          <button data-testid="bb-signal-add" onClick={add} disabled={busy || !body.trim()} className="ml-auto inline-flex items-center gap-1 rounded-md bg-blue-600 px-3 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-60">{busy && <Loader2 className="h-4 w-4 animate-spin" />} Raise</button>
        </div>
        <Textarea data-testid="bb-signal-body" value={body} onChange={(e) => setBody(e.target.value)} rows={2} placeholder="Describe the blocker, help request, escalation, or verification event…" className="bg-white" />
      </div>
    </SectionCard>
  );
}

/* ---------------- Artifacts ---------------- */
function Artifacts({ task, onChange }) {
  const [kind, setKind] = useState("url");
  const [ref, setRef] = useState("");
  const [label, setLabel] = useState("");
  const [busy, setBusy] = useState(false);
  const list = task.artifact_refs || [];
  const add = async () => {
    if (!ref.trim()) return;
    setBusy(true);
    try { await api.post(`/blackboard/tasks/${task.task_id}/artifacts`, { kind, ref: ref.trim(), label: label.trim() }); setRef(""); setLabel(""); toast.success("Artifact attached"); onChange(); }
    catch (e) { toast.error(apiError(e)); } finally { setBusy(false); }
  };
  return (
    <SectionCard title="Artifact References" icon={Paperclip} testId="bb-artifacts">
      <div className="mb-4 space-y-1.5">
        {list.length === 0 && <p className="text-sm text-slate-400">No artifacts attached.</p>}
        {list.map((a) => (
          <div key={a.id} className="flex items-center gap-2 rounded-md border border-slate-100 px-3 py-2 text-sm">
            <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-semibold uppercase text-slate-500">{a.kind}</span>
            {/^https?:\/\//.test(a.ref) ? <a href={a.ref} target="_blank" rel="noreferrer" className="truncate text-blue-600 hover:underline">{a.label || a.ref}</a> : <span className="truncate text-slate-700">{a.label || a.ref}</span>}
          </div>
        ))}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <Select value={kind} onValueChange={setKind}>
          <SelectTrigger data-testid="bb-artifact-kind" className="h-9 w-32"><SelectValue /></SelectTrigger>
          <SelectContent>{["url", "file", "commit", "report", "other"].map((k) => <SelectItem key={k} value={k}>{k}</SelectItem>)}</SelectContent>
        </Select>
        <Input data-testid="bb-artifact-ref" value={ref} onChange={(e) => setRef(e.target.value)} placeholder="Reference (URL, path, commit…)" className="h-9 flex-1" />
        <Input data-testid="bb-artifact-label" value={label} onChange={(e) => setLabel(e.target.value)} placeholder="Label" className="h-9 w-32" />
        <button data-testid="bb-artifact-add" onClick={add} disabled={busy || !ref.trim()} className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60"><Plus className="h-4 w-4" /> Add</button>
      </div>
    </SectionCard>
  );
}

/* ---------------- Closeout ---------------- */
function CloseoutForm({ task, onChange }) {
  const [result, setResult] = useState("");
  const [outcome, setOutcome] = useState("success");
  const [evidence, setEvidence] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async () => {
    if (!result.trim()) return;
    setBusy(true);
    try {
      await api.post(`/blackboard/tasks/${task.task_id}/closeout`, {
        result: result.trim(), outcome,
        evidence_refs: evidence.split("\n").map((s) => s.trim()).filter(Boolean),
      });
      toast.success("Task closed out & sealed");
      onChange();
    } catch (e) { toast.error(apiError(e)); } finally { setBusy(false); }
  };
  return (
    <SectionCard title="Closeout" icon={ShieldCheck} testId="bb-closeout-form">
      <p className="mb-3 text-xs text-slate-500">Close with a result, an honest outcome, and evidence references. The closeout payload is sealed with a SHA-256 hash.</p>
      <div className="space-y-3">
        <Textarea data-testid="bb-closeout-result" value={result} onChange={(e) => setResult(e.target.value)} rows={3} placeholder="Result — what actually happened (including partial or blocked outcomes)…" />
        <div className="grid gap-3 sm:grid-cols-2">
          <Select value={outcome} onValueChange={setOutcome}>
            <SelectTrigger data-testid="bb-closeout-outcome"><SelectValue /></SelectTrigger>
            <SelectContent>{Object.keys(BB_OUTCOME).map((o) => <SelectItem key={o} value={o}>{BB_OUTCOME[o].label}</SelectItem>)}</SelectContent>
          </Select>
        </div>
        <div>
          <label className="mb-1 block text-xs font-medium text-slate-500">Evidence references — one per line</label>
          <Textarea data-testid="bb-closeout-evidence" value={evidence} onChange={(e) => setEvidence(e.target.value)} rows={2} placeholder={"https://ci/run/123\ncommit abc1234"} />
        </div>
        <button data-testid="bb-closeout-submit" onClick={submit} disabled={busy || !result.trim()} className="inline-flex items-center gap-2 rounded-md bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800 disabled:opacity-60">{busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <ShieldCheck className="h-4 w-4" />} Close out & seal</button>
      </div>
    </SectionCard>
  );
}

function CloseoutView({ closeout }) {
  const m = BB_OUTCOME[closeout.outcome] || BB_OUTCOME.success;
  return (
    <SectionCard title="Closeout" icon={Trophy} testId="bb-closeout-view"
      action={<span className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${m.badge}`}>{m.label}</span>}>
      <p className="whitespace-pre-wrap text-sm text-slate-700">{closeout.result}</p>
      {(closeout.evidence_refs || []).length > 0 && (
        <div className="mt-3">
          <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">Evidence</p>
          <ul className="mt-1 space-y-0.5">
            {closeout.evidence_refs.map((e, i) => (
              <li key={i} className="text-sm">{/^https?:\/\//.test(e) ? <a href={e} target="_blank" rel="noreferrer" className="text-blue-600 hover:underline">{e}</a> : <span className="text-slate-700">{e}</span>}</li>
            ))}
          </ul>
        </div>
      )}
      <div className="mt-4 rounded-md border border-slate-200 bg-slate-50 p-3">
        <p className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide text-slate-500"><Hash className="h-3.5 w-3.5" /> SHA-256 result hash</p>
        <p data-testid="bb-result-hash" className="mt-1 break-all font-mono-data text-xs text-slate-600">{closeout.result_hash}</p>
        <p className="mt-2 text-[11px] text-slate-400">Closed {fmtDateTime(closeout.closed_at)} by {closeout.closed_by?.name}</p>
      </div>
    </SectionCard>
  );
}

/* ---------------- Session binding ---------------- */
function SessionBind({ task, onChange }) {
  const [sessions, setSessions] = useState([]);
  const [sel, setSel] = useState("");
  useEffect(() => { api.get("/blackboard/sessions").then((r) => setSessions(r.data.filter((s) => s.status === "active"))).catch(() => {}); }, []);
  const bind = async () => {
    if (!sel) return;
    try { await api.post(`/blackboard/tasks/${task.task_id}/bind-session`, { session_id: sel }); toast.success("Bound to session"); setSel(""); onChange(); }
    catch (e) { toast.error(apiError(e)); }
  };
  const bound = task.session_ids || [];
  return (
    <SectionCard title="Sessions" icon={Database} testId="bb-sessions-bind">
      {bound.length === 0 ? <p className="text-sm text-slate-400">Not bound to any session.</p> : (
        <div className="flex flex-wrap gap-1.5">
          {bound.map((sid) => {
            const s = sessions.find((x) => x.session_id === sid);
            return <span key={sid} className="rounded bg-blue-50 px-2 py-0.5 text-xs text-blue-700">{s?.label || sid}</span>;
          })}
        </div>
      )}
      <div className="mt-3 flex items-center gap-2">
        <Select value={sel} onValueChange={setSel}>
          <SelectTrigger data-testid="bb-bind-select" className="h-9 flex-1"><SelectValue placeholder="Active session…" /></SelectTrigger>
          <SelectContent>
            {sessions.length === 0 ? <SelectItem value="none" disabled>No active sessions</SelectItem> : sessions.map((s) => <SelectItem key={s.session_id} value={s.session_id}>{s.label}</SelectItem>)}
          </SelectContent>
        </Select>
        <button data-testid="bb-bind-btn" onClick={bind} disabled={!sel} className="rounded-md border border-slate-300 bg-white px-3 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-60">Bind</button>
      </div>
    </SectionCard>
  );
}

/* ---------------- Event log ---------------- */
const EVENT_LABEL = {
  "task.created": "Task created",
  "task.status_changed": "Status changed",
  "task.acceptance_set": "Acceptance criteria set",
  "task.checkpoint": "Checkpoint recorded",
  "task.artifact_added": "Artifact added",
  "task.closeout": "Closed out (sealed)",
  "signal.resolved": "Signal resolved",
  "session.bound": "Bound to session",
  "task.claim_boundary_set": "Claim boundary set",
  "task.confidence_set": "Confidence graded",
};

function EventLog({ events }) {
  return (
    <SectionCard title="Append-only Event Log" icon={History} testId="bb-event-log">
      <p className="mb-3 flex items-center gap-1.5 text-[11px] text-slate-400"><Hash className="h-3 w-3" /> {events.length} events · tamper-evident SHA-256 chain</p>
      <ol className="space-y-2.5 border-l border-slate-200 pl-4">
        {events.map((e) => (
          <li key={e.event_id} className="relative">
            <span className="absolute -left-[21px] top-1 h-2.5 w-2.5 rounded-full bg-slate-300 ring-2 ring-white" />
            <p className="text-xs font-medium text-slate-700">{EVENT_LABEL[e.type] || e.type}</p>
            <p className="text-[11px] text-slate-400">{fmtDateTime(e.ts)} · {e.actor?.name}{e.actor?.type === "agent" ? " (agent)" : ""}</p>
          </li>
        ))}
      </ol>
    </SectionCard>
  );
}


/* ---------------- Confidence badge + picker ---------------- */
export function ConfidenceBadge({ value }) {
  const m = BB_CONFIDENCE[value] || BB_CONFIDENCE.inferred;
  return (
    <span className={`inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] font-medium ${m.badge}`}>
      <span className={`h-1.5 w-1.5 rounded-full ${m.dot}`} /> {m.label}
    </span>
  );
}

function ConfidencePicker({ value, auto, onSet, testId }) {
  const isOverride = value !== auto;
  return (
    <Select value={isOverride ? value : "auto"} onValueChange={onSet}>
      <SelectTrigger data-testid={testId} className="h-7 w-40 text-xs"><SelectValue /></SelectTrigger>
      <SelectContent>
        <SelectItem value="auto">Auto · {BB_CONFIDENCE[auto]?.label || auto}</SelectItem>
        {Object.keys(BB_CONFIDENCE).map((k) => <SelectItem key={k} value={k}>{BB_CONFIDENCE[k].label}</SelectItem>)}
      </SelectContent>
    </Select>
  );
}

/* ---------------- Claim boundary editor ---------------- */
function ClaimBoundary({ task, onChange }) {
  const initial = () => {
    const cb = task.claim_boundary || {};
    const o = {};
    BB_CLAIM.forEach((c) => { o[c.key] = (cb[c.key] || []).join("\n"); });
    return o;
  };
  const [draft, setDraft] = useState(initial);
  const [busy, setBusy] = useState(false);
  const [dirty, setDirty] = useState(false);

  const update = (key, val) => { setDraft({ ...draft, [key]: val }); setDirty(true); };
  const save = async () => {
    setBusy(true);
    try {
      const payload = {};
      BB_CLAIM.forEach((c) => { payload[c.key] = draft[c.key].split("\n").map((s) => s.trim()).filter(Boolean); });
      await api.put(`/blackboard/tasks/${task.task_id}/claim-boundary`, payload);
      toast.success("Claim boundary saved");
      setDirty(false);
      onChange();
    } catch (e) { toast.error(apiError(e)); } finally { setBusy(false); }
  };

  return (
    <SectionCard title="Claim Boundary" icon={ShieldQuestion} testId="bb-claim-boundary"
      action={dirty && <button data-testid="bb-claim-save" onClick={save} disabled={busy} className="inline-flex items-center gap-1 rounded-md bg-blue-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-blue-700 disabled:opacity-60">{busy && <Loader2 className="h-3.5 w-3.5 animate-spin" />} Save</button>}>
      <p className="mb-3 text-xs text-slate-500">What can be safely said about this work — grouped so reviewers never overstate it.</p>
      <div className="grid gap-3 sm:grid-cols-2">
        {BB_CLAIM.map((c) => (
          <div key={c.key} className={`rounded-md border p-2.5 ${c.ring}`}>
            <p className={`mb-1.5 text-[11px] font-semibold uppercase tracking-wide ${c.accent}`}>{c.label}</p>
            <Textarea data-testid={`bb-claim-${c.key}`} value={draft[c.key]} onChange={(e) => update(c.key, e.target.value)} rows={2} placeholder="One statement per line…" className="bg-white text-xs" />
          </div>
        ))}
      </div>
    </SectionCard>
  );
}

/* ---------------- Proof Packet dialog ---------------- */
function downloadBlob(path, filename) {
  return api.get(path, { responseType: "blob" }).then((res) => {
    const url = window.URL.createObjectURL(new Blob([res.data]));
    const a = document.createElement("a"); a.href = url; a.download = filename;
    document.body.appendChild(a); a.click(); a.remove(); window.URL.revokeObjectURL(url);
  });
}

function ProofPacketDialog({ taskId, open, onOpenChange, onOverride }) {
  const [packet, setPacket] = useState(null);
  const [loading, setLoading] = useState(false);

  const load = useCallback(() => {
    if (!open) return;
    setLoading(true);
    api.get(`/blackboard/tasks/${taskId}/proof-packet`)
      .then((r) => setPacket(r.data))
      .catch((e) => toast.error(apiError(e)))
      .finally(() => setLoading(false));
  }, [taskId, open]);
  useEffect(() => { load(); }, [load]);

  const setConfidence = async (item_id, confidence) => {
    try {
      await api.patch(`/blackboard/tasks/${taskId}/confidence`, { item_id, confidence });
      setPacket((p) => {
        if (!p) return p;
        const evidence = (p.evidence || []).map((e) =>
          e.id === item_id ? { ...e, confidence: confidence === "auto" ? e.auto_confidence : confidence } : e);
        const summary = {};
        Object.keys(BB_CONFIDENCE).forEach((k) => { summary[k] = 0; });
        evidence.forEach((e) => { summary[e.confidence] = (summary[e.confidence] || 0) + 1; });
        return { ...p, evidence, confidence_summary: summary };
      });
      onOverride && onOverride();
    } catch (e) { toast.error(apiError(e)); }
  };

  const integ = packet?.integrity || {};
  const verdict = integ.intact ? "Verified intact" : (integ.chained ? "Chain broken" : "No chain");

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[88vh] overflow-y-auto sm:max-w-3xl">
        <DialogHeader>
          <DialogTitle className="flex items-center gap-2"><PackageCheck className="h-5 w-5 text-slate-900" /> Proof Packet — {taskId}</DialogTitle>
          <DialogDescription>Reconstruct AI-assisted work from instruction to proof packet.</DialogDescription>
        </DialogHeader>

        {loading || !packet ? <Spinner /> : (
          <div className="space-y-5">
            <div className="flex flex-wrap items-center gap-2 rounded-md border border-slate-200 bg-slate-50 px-3 py-2 text-[11px] font-mono-data text-slate-500">
              <span className="rounded bg-slate-900 px-1.5 py-0.5 text-white">{packet.product_id || "if.blackboard"}</span>
              <span>{packet.artifact_kind || "proof_packet"}</span>
              <span className="text-slate-300">·</span>
              <span>tenant {packet.tenant_id}</span>
              <span className="text-slate-300">·</span>
              <span>project {packet.project_id}</span>
            </div>
            <div className="flex flex-wrap gap-2">
              <button data-testid="bb-packet-pdf" onClick={() => downloadBlob(`/blackboard/tasks/${taskId}/proof-packet.pdf`, `proof_packet_${taskId}.pdf`).catch((e) => toast.error(apiError(e)))} className="inline-flex items-center gap-2 rounded-md bg-slate-900 px-3.5 py-2 text-sm font-medium text-white hover:bg-slate-800"><FileText className="h-4 w-4" /> Download PDF</button>
              <button data-testid="bb-packet-json" onClick={() => downloadBlob(`/blackboard/tasks/${taskId}/proof-packet.json`, `proof_packet_${taskId}.json`).catch((e) => toast.error(apiError(e)))} className="inline-flex items-center gap-2 rounded-md border border-slate-300 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"><FileJson className="h-4 w-4" /> Download JSON</button>
            </div>

            {/* Integrity */}
            <div className={`rounded-md border p-4 ${integ.intact ? "border-emerald-200 bg-emerald-50/60" : "border-amber-200 bg-amber-50/60"}`}>
              <p className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-600"><ShieldCheck className="h-4 w-4" /> Integrity — {verdict}</p>
              <div className="mt-2 grid grid-cols-3 gap-3 text-sm">
                <div><p className="text-[11px] text-slate-400">Events</p><p className="font-mono-data text-slate-800">{integ.total}</p></div>
                <div><p className="text-[11px] text-slate-400">Chained</p><p className="font-mono-data text-slate-800">{integ.chained}</p></div>
                <div><p className="text-[11px] text-slate-400">Status</p><p data-testid="bb-packet-integrity" className={`font-medium ${integ.intact ? "text-emerald-700" : "text-amber-700"}`}>{verdict}</p></div>
              </div>
              {integ.result_hash && <p className="mt-2 break-all font-mono-data text-[11px] text-slate-500"><Hash className="mr-1 inline h-3 w-3" />{integ.result_hash}</p>}
            </div>

            {/* Proof Packet v1 — contract truth (IF-3857) */}
            {packet.v1 && (() => {
              const v1 = packet.v1;
              const ver = packet.verification || {};
              const sm = v1.claim_boundary?.summary || {};
              const red = v1.redaction_manifest?.summary || {};
              const range = v1.event_range || {};
              return (
                <div data-testid="bb-packet-v1" className="rounded-md border border-slate-200 bg-white p-4">
                  <div className="mb-2 flex flex-wrap items-center gap-2">
                    <p className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wide text-slate-600"><PackageCheck className="h-4 w-4" /> Proof Packet v1 — contract truth</p>
                    <span data-testid="bb-v1-valid" className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-semibold ${ver.ok ? "border-emerald-200 bg-emerald-50 text-emerald-700" : "border-rose-200 bg-rose-50 text-rose-700"}`}>{ver.ok ? <Check className="h-3 w-3" /> : <AlertTriangle className="h-3 w-3" />}{ver.ok ? "contract valid" : "contract invalid"}</span>
                    <span className="rounded bg-slate-100 px-1.5 py-0.5 text-[10px] font-mono-data text-slate-500">{v1.integrity?.integrity_class}</span>
                  </div>
                  <div className="grid gap-2 text-[11px] font-mono-data text-slate-500 sm:grid-cols-2">
                    <span>schema: {v1.schema_version}</span>
                    <span>events: {range.first_event_id} → {range.last_event_id} ({range.event_count})</span>
                  </div>

                  <p className="mt-3 text-[11px] font-semibold uppercase tracking-wide text-slate-400">Claim-boundary summary</p>
                  <div className="mt-1 flex flex-wrap gap-1.5">
                    {Object.entries(sm).map(([k, v]) => (
                      <span key={k} className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-medium ${(BB_CONFIDENCE[k] || {}).badge || "bg-slate-100 text-slate-600 border-slate-200"}`}>{(BB_CONFIDENCE[k] || {}).label || k}: {v}</span>
                    ))}
                  </div>
                  {(v1.claim_boundary?.blocked_claims || []).length > 0 && (
                    <ul className="mt-2 space-y-0.5 text-xs text-rose-700">
                      {v1.claim_boundary.blocked_claims.map((b, i) => (
                        <li key={i}><span className="font-medium">Blocked:</span> {b.claim} <span className="text-slate-400">— {b.reason}</span></li>
                      ))}
                    </ul>
                  )}

                  <div className="mt-3 grid gap-3 sm:grid-cols-2">
                    <div>
                      <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">Redaction manifest</p>
                      <p className="mt-1 text-xs text-slate-600">none: {red.none || 0} · partial: {red.partial || 0} · removed: {red.removed || 0}</p>
                      <p className="mt-1 break-all font-mono-data text-[10px] text-slate-400">{v1.redaction_manifest?.manifest_sha256}</p>
                    </div>
                    <div>
                      <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">Integrity seals</p>
                      <p className="mt-1 break-all font-mono-data text-[10px] text-slate-500"><Hash className="mr-1 inline h-3 w-3" />packet: {v1.integrity?.packet_sha256}</p>
                      <p className="mt-0.5 break-all font-mono-data text-[10px] text-slate-500"><Hash className="mr-1 inline h-3 w-3" />chain root: {v1.hash_chain_root}</p>
                    </div>
                  </div>

                  <p className="mt-3 text-[11px] font-semibold uppercase tracking-wide text-slate-400">Explicit non-claims</p>
                  <ul className="mt-1 list-inside list-disc text-xs text-slate-600">
                    {(v1.non_claims || []).map((x, i) => <li key={i}>{x}</li>)}
                  </ul>
                </div>
              );
            })()}

            {/* Authorization & scope */}
            <div className="grid gap-3 text-sm sm:grid-cols-2">
              <div className="rounded-md border border-slate-200 p-3">
                <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">Authorization</p>
                <p className="mt-1 text-slate-700">Owner: {packet.authorization?.owner || "—"}</p>
                <p className="text-slate-700">By: {packet.authorization?.created_by?.name} {packet.authorization?.created_by?.type === "agent" && <span className="rounded bg-violet-100 px-1 text-[9px] font-semibold uppercase text-violet-700">agent</span>}</p>
              </div>
              <div className="rounded-md border border-slate-200 p-3">
                <p className="text-[11px] font-semibold uppercase tracking-wide text-slate-400">Scope</p>
                <p className="mt-1 text-slate-700">Tool: {packet.scope?.linked_tool || "—"}</p>
                <p className="text-slate-700">DoD: {(packet.scope?.acceptance_criteria || []).filter((c) => c.done).length}/{(packet.scope?.acceptance_criteria || []).length} met</p>
              </div>
            </div>

            {/* Evidence + confidence */}
            <div>
              <div className="mb-2 flex flex-wrap items-center gap-2">
                <p className="text-sm font-semibold text-slate-800">Evidence &amp; confidence</p>
                {Object.entries(packet.confidence_summary || {}).filter(([, v]) => v > 0).map(([k, v]) => (
                  <span key={k} className={`inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[10px] font-medium ${(BB_CONFIDENCE[k] || {}).badge}`}>{(BB_CONFIDENCE[k] || {}).label}: {v}</span>
                ))}
              </div>
              {(packet.evidence || []).length === 0 ? <p className="text-sm text-slate-400">No evidence items.</p> : (
                <div className="overflow-hidden rounded-md border border-slate-200">
                  <table className="w-full text-sm">
                    <thead><tr className="border-b border-slate-200 bg-slate-50/60 text-left"><th className="px-3 py-2 text-[11px] font-semibold uppercase text-slate-500">Source</th><th className="px-3 py-2 text-[11px] font-semibold uppercase text-slate-500">Reference</th><th className="px-3 py-2 text-[11px] font-semibold uppercase text-slate-500">Confidence</th></tr></thead>
                    <tbody>
                      {packet.evidence.map((e) => (
                        <tr key={e.id} className="border-b border-slate-100 last:border-0">
                          <td className="px-3 py-2 text-slate-500">{e.source}</td>
                          <td className="px-3 py-2"><span className="block max-w-xs truncate text-slate-700">{e.label}</span></td>
                          <td className="px-3 py-2"><ConfidencePicker testId={`bb-conf-${e.id}`} value={e.confidence} auto={e.auto_confidence} onSet={(v) => setConfidence(e.id, v)} /></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>

            {/* Claim boundary */}
            <div>
              <p className="mb-2 text-sm font-semibold text-slate-800">Claim boundary</p>
              <div className="grid gap-2 sm:grid-cols-2">
                {BB_CLAIM.map((c) => {
                  const items = (packet.claim_boundary || {})[c.key] || [];
                  return (
                    <div key={c.key} className={`rounded-md border p-2.5 ${c.ring}`}>
                      <p className={`text-[11px] font-semibold uppercase tracking-wide ${c.accent}`}>{c.label}</p>
                      {items.length === 0 ? <p className="mt-1 text-xs text-slate-400">—</p> : (
                        <ul className="mt-1 list-inside list-disc text-xs text-slate-700">{items.map((x, i) => <li key={i}>{x}</li>)}</ul>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Receipts + Access */}
            <div className="grid gap-3 sm:grid-cols-2">
              <div className="rounded-md border border-slate-200 p-3">
                <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-slate-400">Receipts</p>
                {(packet.receipts || []).length === 0 ? <p className="text-xs text-slate-400">None.</p> : (
                  <ul className="space-y-1.5">
                    {packet.receipts.map((r, i) => (
                      <li key={i} className="text-xs">
                        <span className="rounded bg-slate-100 px-1.5 py-0.5 font-medium text-slate-600">{r.kind}</span>
                        <span className="ml-1 text-slate-400">{r.scope}</span>
                        <p className="mt-0.5 break-all font-mono-data text-[10px] text-slate-500">{r.ref}</p>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
              <div className="rounded-md border border-slate-200 p-3">
                <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-slate-400">Recent proof access</p>
                {(packet.access_log_summary || []).length === 0 ? <p className="text-xs text-slate-400">No access recorded.</p> : (
                  <ul className="space-y-1 text-xs text-slate-600">
                    {packet.access_log_summary.slice(0, 6).map((a, i) => (
                      <li key={i} className="flex items-center justify-between gap-2">
                        <span className="truncate">{a.viewer}</span>
                        <span className="shrink-0 rounded bg-slate-100 px-1.5 py-0.5 text-[10px] text-slate-500">{a.surface}</span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </div>

            <p className="border-t border-slate-100 pt-3 text-[11px] leading-relaxed text-slate-400">{packet.disclaimer}</p>
          </div>
        )}
      </DialogContent>
    </Dialog>
  );
}
