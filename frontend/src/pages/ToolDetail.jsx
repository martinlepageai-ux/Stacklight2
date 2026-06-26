import { useEffect, useState, useCallback } from "react";
import { useParams, useNavigate } from "react-router-dom";
import api, { apiError, downloadFile } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { Card, Spinner, PageHeader } from "@/components/Primitives";
import { RiskBadge, StatusBadge } from "@/components/Badges";
import { RISK_TIER, fmtDate, fmtDateTime } from "@/lib/meta";
import { RadarChart, PolarGrid, PolarAngleAxis, Radar, ResponsiveContainer, Tooltip } from "recharts";
import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Checkbox } from "@/components/ui/checkbox";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { toast } from "sonner";
import {
  ArrowLeft, Download, ShieldAlert, CalendarPlus, Check, X, RotateCcw, Plus, Trash2,
  Activity, Database, ClipboardCheck, AlertTriangle, CalendarClock, Loader2,
} from "lucide-react";

const SUGGESTED_CONDITIONS = [
  "May not receive full account numbers or SSNs",
  "All outputs must be human-reviewed before publication",
  "Mandatory user training before access is granted",
  "Quarterly reassessment required",
  "No connection to internal production systems",
];

const HIGH_CHECKLIST = [
  "Legal sign-off obtained",
  "Security review completed",
  "Data Processing Agreement verified",
  "Article 9–15 documentation reviewed",
];

const EVENT_ICON = { registration: Database, approval: ClipboardCheck, incident: AlertTriangle, review: CalendarClock, evidence: ShieldAlert, status: Activity };

export default function ToolDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { user } = useAuth();
  const [data, setData] = useState(null);

  const load = useCallback(async () => {
    const { data } = await api.get(`/tools/${id}/evidence`);
    setData(data);
  }, [id]);

  useEffect(() => { load(); }, [load]);

  if (!data) return <Spinner />;
  const { tool, events, incidents, reviews } = data;
  const ra = tool.risk_assessment || {};
  const reg = ra.regulatory || {};
  const canReview = ["admin", "compliance_manager", "reviewer"].includes(user?.role);
  const radarData = (ra.dimensions || []).map((d) => ({ dimension: d.name.replace(/ /g, "\n"), score: d.score, full: d }));
  const tierColor = RISK_TIER[tool.risk_tier]?.chart || "#64748b";

  const exportPdf = () => downloadFile(`/tools/${id}/export/pdf`, `evidence_${tool.name.replace(/ /g, "_")}.pdf`);

  const suspend = async () => { await api.post(`/tools/${id}/suspend`); toast.success("Tool suspended"); load(); };
  const triggerReview = async () => { await api.post(`/tools/${id}/trigger-review`); toast.success("Review triggered"); load(); };

  return (
    <div>
      <button onClick={() => navigate("/registry")} className="mb-4 inline-flex items-center gap-1.5 text-sm text-slate-500 transition-colors hover:text-slate-900" data-testid="back-to-registry">
        <ArrowLeft className="h-4 w-4" /> Registry
      </button>

      <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <div className="flex items-center gap-3">
            <h1 className="font-display text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">{tool.name}</h1>
            <RiskBadge tier={tool.risk_tier} />
            <StatusBadge status={tool.status} />
          </div>
          <p className="mt-1 text-sm text-slate-500">{tool.vendor} · {tool.use_case_category} · {tool.business_unit || "No business unit"}</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button data-testid="tool-export-pdf" onClick={exportPdf} className="inline-flex items-center gap-2 rounded-md border border-slate-200 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50">
            <Download className="h-4 w-4" /> Evidence package
          </button>
          {tool.status === "approved" && (
            <button data-testid="tool-trigger-review" onClick={triggerReview} className="inline-flex items-center gap-2 rounded-md border border-slate-200 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50">
              <CalendarPlus className="h-4 w-4" /> Trigger review
            </button>
          )}
          {canReview && tool.status === "approved" && (
            <button data-testid="tool-suspend" onClick={suspend} className="inline-flex items-center gap-2 rounded-md border border-rose-200 bg-white px-3.5 py-2 text-sm font-medium text-rose-600 transition-colors hover:bg-rose-50">
              <ShieldAlert className="h-4 w-4" /> Suspend
            </button>
          )}
        </div>
      </div>

      <Tabs defaultValue="overview">
        <TabsList className="mb-5">
          <TabsTrigger value="overview" data-testid="tab-overview">Overview</TabsTrigger>
          <TabsTrigger value="regulatory" data-testid="tab-regulatory">Regulatory</TabsTrigger>
          <TabsTrigger value="evidence" data-testid="tab-evidence">Evidence Chain</TabsTrigger>
          <TabsTrigger value="incidents" data-testid="tab-incidents">Incidents ({incidents.length})</TabsTrigger>
          <TabsTrigger value="reviews" data-testid="tab-reviews">Reviews ({reviews.length})</TabsTrigger>
        </TabsList>

        {/* OVERVIEW */}
        <TabsContent value="overview">
          <div className="grid gap-4 lg:grid-cols-5">
            <Card className="p-6 lg:col-span-3">
              <h3 className="font-display text-base font-semibold text-slate-900">Automated Risk Assessment</h3>
              <p className="text-xs text-slate-500">Composite score {ra.overall_score} / {ra.max_score} → <span className={RISK_TIER[tool.risk_tier]?.text}>{tool.risk_tier} risk</span></p>
              <div className="mt-2 h-64">
                <ResponsiveContainer width="100%" height="100%">
                  <RadarChart data={radarData} outerRadius="72%">
                    <PolarGrid stroke="#e2e8f0" />
                    <PolarAngleAxis dataKey="dimension" tick={{ fontSize: 10, fill: "#475569" }} />
                    <Radar dataKey="score" stroke={tierColor} fill={tierColor} fillOpacity={0.25} strokeWidth={2} />
                    <Tooltip contentStyle={{ borderRadius: 6, border: "1px solid #e2e8f0", fontSize: 12 }} formatter={(v) => [`${v} / 5`, "Score"]} />
                  </RadarChart>
                </ResponsiveContainer>
              </div>
              <div className="mt-3 space-y-2">
                {(ra.dimensions || []).map((d) => (
                  <div key={d.key} className="flex items-center gap-3 text-sm">
                    <span className="w-44 shrink-0 text-slate-600">{d.name}</span>
                    <div className="h-2 flex-1 overflow-hidden rounded-full bg-slate-100">
                      <div className="h-full rounded-full" style={{ width: `${(d.score / 5) * 100}%`, backgroundColor: tierColor }} />
                    </div>
                    <span className="w-8 text-right font-mono-data text-xs font-medium text-slate-700">{d.score}/5</span>
                  </div>
                ))}
              </div>
            </Card>

            <div className="space-y-4 lg:col-span-2">
              <Card className="p-6">
                <h3 className="font-display text-base font-semibold text-slate-900">Registration</h3>
                <dl className="mt-3 space-y-2.5 text-sm">
                  <KV k="Use case" v={tool.use_case_category} />
                  <KV k="Description" v={tool.use_case_description || "—"} />
                  <KV k="Data inputs" v={(tool.data_inputs || []).join(", ") || "—"} />
                  <KV k="Decision impact" v={tool.decision_impact} />
                  <KV k="Human oversight" v={tool.human_oversight_level} />
                  <KV k="User population" v={tool.user_population || "—"} />
                  <KV k="Requested by" v={tool.requesting_user_name} />
                  <KV k="Registered" v={fmtDate(tool.created_at)} />
                  <KV k="Next review" v={fmtDate(tool.next_review_at)} />
                </dl>
              </Card>
            </div>
          </div>

          <ApprovalPanel tool={tool} canReview={canReview} onDone={load} />
        </TabsContent>

        {/* REGULATORY */}
        <TabsContent value="regulatory">
          <RegulatoryTab tool={tool} reg={reg} onUpdate={load} />
        </TabsContent>

        {/* EVIDENCE */}
        <TabsContent value="evidence">
          <Card className="p-6">
            <h3 className="font-display text-base font-semibold text-slate-900">Evidence Chain</h3>
            <p className="text-xs text-slate-500">Every governance event, timestamped. This is the audit trail.</p>
            <ol className="mt-5 space-y-0">
              {events.map((e, i) => {
                const Icon = EVENT_ICON[e.type] || Activity;
                return (
                  <li key={e.event_id} className="relative flex gap-4 pb-6 last:pb-0" data-testid="evidence-event">
                    {i < events.length - 1 && <span className="absolute left-[15px] top-8 h-full w-px bg-slate-200" />}
                    <div className="z-10 flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-slate-200 bg-white text-slate-500">
                      <Icon className="h-4 w-4" strokeWidth={1.75} />
                    </div>
                    <div className="pt-1">
                      <p className="text-sm text-slate-800">{e.description}</p>
                      <p className="text-xs text-slate-400">{e.actor_name} · {fmtDateTime(e.created_at)}</p>
                    </div>
                  </li>
                );
              })}
            </ol>
          </Card>
        </TabsContent>

        {/* INCIDENTS */}
        <TabsContent value="incidents">
          <IncidentsTab toolId={id} incidents={incidents} onDone={load} />
        </TabsContent>

        {/* REVIEWS */}
        <TabsContent value="reviews">
          <ReviewsTab reviews={reviews} onDone={load} />
        </TabsContent>
      </Tabs>
    </div>
  );
}

function KV({ k, v }) {
  return (
    <div className="flex items-start justify-between gap-3 border-b border-slate-50 pb-2 last:border-0">
      <dt className="shrink-0 text-xs font-medium uppercase tracking-wide text-slate-400">{k}</dt>
      <dd className="text-right text-slate-700">{v}</dd>
    </div>
  );
}

function ApprovalPanel({ tool, canReview, onDone }) {
  const pending = ["pending_review", "changes_requested"].includes(tool.status);
  const [conditions, setConditions] = useState(tool.conditions || []);
  const [newCond, setNewCond] = useState("");
  const [notes, setNotes] = useState("");
  const [checklist, setChecklist] = useState(HIGH_CHECKLIST.map((item) => ({ item, checked: false })));
  const [busy, setBusy] = useState("");

  const addCond = (c) => { if (c && !conditions.includes(c)) setConditions([...conditions, c]); setNewCond(""); };
  const removeCond = (c) => setConditions(conditions.filter((x) => x !== c));
  const toggleCheck = (item) => setChecklist(checklist.map((c) => c.item === item ? { ...c, checked: !c.checked } : c));

  const decide = async (decision) => {
    setBusy(decision);
    try {
      await api.post(`/approvals/${tool.tool_id}/decision`, {
        decision, conditions, notes,
        checklist: tool.risk_tier === "High" ? checklist : [],
      });
      toast.success(`Decision recorded: ${decision.replace("_", " ")}`);
      onDone();
    } catch (err) { toast.error(apiError(err)); }
    finally { setBusy(""); }
  };

  if (!pending) {
    return (
      <Card className="mt-4 p-6">
        <h3 className="font-display text-base font-semibold text-slate-900">Approval Record</h3>
        {tool.approval ? (
          <div className="mt-3 space-y-2.5 text-sm">
            <KV k="Decision" v={tool.approval.decision} />
            <KV k="Decided by" v={tool.approval.decided_by_name} />
            <KV k="Decided at" v={fmtDateTime(tool.approval.decided_at)} />
            {tool.approval.notes && <KV k="Notes" v={tool.approval.notes} />}
            {(tool.conditions || []).length > 0 && (
              <div className="pt-2">
                <p className="text-xs font-medium uppercase tracking-wide text-slate-400">Conditions imposed</p>
                <ul className="mt-2 space-y-1.5">
                  {tool.conditions.map((c) => (
                    <li key={c} className="flex items-start gap-2 text-slate-700"><Check className="mt-0.5 h-4 w-4 shrink-0 text-emerald-600" />{c}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        ) : <p className="mt-2 text-sm text-slate-500">No formal approval record.</p>}
      </Card>
    );
  }

  return (
    <Card className="mt-4 border-blue-200 p-6">
      <div className="flex items-center justify-between">
        <h3 className="font-display text-base font-semibold text-slate-900">Review & Decision</h3>
        <span className="text-xs text-slate-500">{tool.risk_tier === "High" ? "High risk — Legal & Security sign-off required" : "Compliance manager review"}</span>
      </div>

      {!canReview ? (
        <p className="mt-3 text-sm text-amber-700">This registration is awaiting reviewer action. You do not have reviewer permissions.</p>
      ) : (
        <div className="mt-4 space-y-5">
          {tool.risk_tier === "High" && (
            <div>
              <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Sign-off checklist</p>
              <div className="space-y-2">
                {checklist.map((c) => (
                  <label key={c.item} data-testid={`checklist-${c.item}`} className="flex cursor-pointer items-center gap-2.5 text-sm text-slate-700">
                    <Checkbox checked={c.checked} onCheckedChange={() => toggleCheck(c.item)} /> {c.item}
                  </label>
                ))}
              </div>
            </div>
          )}

          <div>
            <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Approval conditions</p>
            <div className="mb-2 flex flex-wrap gap-1.5">
              {SUGGESTED_CONDITIONS.map((c) => (
                <button key={c} type="button" onClick={() => addCond(c)} data-testid="suggested-condition" className="rounded-full border border-slate-200 px-2.5 py-1 text-xs text-slate-600 transition-colors hover:border-blue-300 hover:bg-blue-50">+ {c}</button>
              ))}
            </div>
            <div className="flex gap-2">
              <Input data-testid="condition-input" value={newCond} onChange={(e) => setNewCond(e.target.value)} placeholder="Add a custom condition…" onKeyDown={(e) => e.key === "Enter" && (e.preventDefault(), addCond(newCond))} />
              <button onClick={() => addCond(newCond)} data-testid="add-condition-btn" className="rounded-md border border-slate-200 px-3 text-slate-600 hover:bg-slate-50"><Plus className="h-4 w-4" /></button>
            </div>
            {conditions.length > 0 && (
              <ul className="mt-3 space-y-1.5">
                {conditions.map((c) => (
                  <li key={c} className="flex items-center justify-between rounded-md bg-slate-50 px-3 py-1.5 text-sm text-slate-700" data-testid="condition-item">
                    {c}
                    <button onClick={() => removeCond(c)} className="text-slate-400 hover:text-rose-600"><Trash2 className="h-3.5 w-3.5" /></button>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div>
            <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Reviewer notes</p>
            <Textarea data-testid="reviewer-notes" value={notes} onChange={(e) => setNotes(e.target.value)} rows={2} placeholder="What evidence was assessed?" />
          </div>

          <div className="flex flex-wrap gap-2 border-t border-slate-100 pt-4">
            <button data-testid="approve-btn" disabled={busy} onClick={() => decide("approve")} className="inline-flex items-center gap-2 rounded-md bg-emerald-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-emerald-700 disabled:opacity-60">
              {busy === "approve" ? <Loader2 className="h-4 w-4 animate-spin" /> : <Check className="h-4 w-4" />} Approve
            </button>
            <button data-testid="request-changes-btn" disabled={busy} onClick={() => decide("request_changes")} className="inline-flex items-center gap-2 rounded-md border border-amber-300 bg-white px-4 py-2 text-sm font-medium text-amber-700 transition-colors hover:bg-amber-50 disabled:opacity-60">
              <RotateCcw className="h-4 w-4" /> Request changes
            </button>
            <button data-testid="decline-btn" disabled={busy} onClick={() => decide("decline")} className="inline-flex items-center gap-2 rounded-md border border-rose-300 bg-white px-4 py-2 text-sm font-medium text-rose-700 transition-colors hover:bg-rose-50 disabled:opacity-60">
              <X className="h-4 w-4" /> Decline
            </button>
          </div>
        </div>
      )}
    </Card>
  );
}

function RegulatoryTab({ tool, reg, onUpdate }) {
  const eu = reg.eu_ai_act || {};
  const articles = reg.eu_articles || [];
  const nist = reg.nist || [];
  const sectoral = reg.sectoral || {};

  const toggleArticle = async (a) => { await api.patch(`/tools/${tool.tool_id}/article`, { article_id: a.id, documented: !a.documented }); onUpdate(); };
  const setNist = async (fn, status) => { await api.patch(`/tools/${tool.tool_id}/nist`, { function: fn, status }); onUpdate(); };

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      <Card className="p-6">
        <h3 className="font-display text-base font-semibold text-slate-900">EU AI Act</h3>
        <div className="mt-3 flex items-center gap-2">
          <span className={`rounded-full border px-2.5 py-0.5 text-xs font-medium ${eu.category === "Prohibited" || eu.category === "High-risk (Annex III)" ? "border-rose-200 bg-rose-50 text-rose-700" : "border-slate-200 bg-slate-50 text-slate-700"}`}>{eu.category}</span>
        </div>
        {eu.annex_area && <p className="mt-2 text-sm text-slate-600">{eu.annex_area}</p>}
        {articles.length > 0 ? (
          <div className="mt-4">
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Article 9–15 documentation</p>
            <div className="mt-2 space-y-1.5">
              {articles.map((a) => (
                <label key={a.id} data-testid={`article-${a.id}`} className="flex cursor-pointer items-start gap-2.5 rounded-md border border-slate-100 p-2.5 text-sm hover:bg-slate-50">
                  <Checkbox checked={a.documented} onCheckedChange={() => toggleArticle(a)} className="mt-0.5" />
                  <span className="text-slate-700">{a.label}</span>
                </label>
              ))}
            </div>
          </div>
        ) : <p className="mt-4 text-sm text-slate-500">Not classified high-risk — Article 9–15 documentation not required.</p>}
      </Card>

      <div className="space-y-4">
        <Card className="p-6">
          <h3 className="font-display text-base font-semibold text-slate-900">NIST AI RMF Profile</h3>
          <div className="mt-3 space-y-2">
            {nist.map((n) => (
              <div key={n.function} className="flex items-center justify-between gap-3" data-testid={`nist-${n.function}`}>
                <span className="text-sm text-slate-700">{n.function}</span>
                <Select value={n.status} onValueChange={(v) => setNist(n.function, v)}>
                  <SelectTrigger className="h-8 w-40 text-xs"><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="outstanding">Outstanding</SelectItem>
                    <SelectItem value="in_progress">In progress</SelectItem>
                    <SelectItem value="documented">Documented</SelectItem>
                  </SelectContent>
                </Select>
              </div>
            ))}
          </div>
        </Card>

        <Card className="p-6">
          <h3 className="font-display text-base font-semibold text-slate-900">Sectoral Flags</h3>
          <div className="mt-3 space-y-2 text-sm">
            <FlagRow label="HIPAA (Protected Health Information)" on={sectoral.hipaa} />
            <FlagRow label="NYC Local Law 144 (employment decisions)" on={sectoral.ll144} />
            <FlagRow label="Financial Services / DORA" on={sectoral.financial_services} />
          </div>
        </Card>
      </div>
    </div>
  );
}

function FlagRow({ label, on }) {
  return (
    <div className="flex items-center justify-between rounded-md border border-slate-100 px-3 py-2">
      <span className="text-slate-700">{label}</span>
      <span className={`rounded-full border px-2.5 py-0.5 text-xs font-medium ${on ? "border-rose-200 bg-rose-50 text-rose-700" : "border-emerald-200 bg-emerald-50 text-emerald-700"}`}>{on ? "Triggered" : "Not applicable"}</span>
    </div>
  );
}

function IncidentsTab({ toolId, incidents, onDone }) {
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState({ title: "", type: "Unexpected output", severity: "Medium", description: "" });
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    setBusy(true);
    try {
      await api.post("/incidents", { ...form, tool_id: toolId });
      toast.success("Incident logged");
      setForm({ title: "", type: "Unexpected output", severity: "Medium", description: "" });
      setOpen(false); onDone();
    } catch (err) { toast.error(apiError(err)); } finally { setBusy(false); }
  };

  return (
    <Card className="p-6">
      <div className="flex items-center justify-between">
        <h3 className="font-display text-base font-semibold text-slate-900">Incidents</h3>
        <button data-testid="log-incident-btn" onClick={() => setOpen(!open)} className="inline-flex items-center gap-2 rounded-md border border-slate-200 px-3 py-1.5 text-sm font-medium text-slate-700 hover:bg-slate-50"><Plus className="h-4 w-4" /> Log incident</button>
      </div>

      {open && (
        <div className="mt-4 space-y-3 rounded-md border border-slate-200 bg-slate-50 p-4">
          <Input data-testid="incident-title" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} placeholder="Incident title" />
          <div className="grid gap-3 sm:grid-cols-2">
            <Select value={form.type} onValueChange={(v) => setForm({ ...form, type: v })}>
              <SelectTrigger data-testid="incident-type"><SelectValue /></SelectTrigger>
              <SelectContent>
                {["Unexpected output", "Data handling violation", "User complaint", "Vendor security event", "Unauthorized use"].map((t) => <SelectItem key={t} value={t}>{t}</SelectItem>)}
              </SelectContent>
            </Select>
            <Select value={form.severity} onValueChange={(v) => setForm({ ...form, severity: v })}>
              <SelectTrigger data-testid="incident-severity"><SelectValue /></SelectTrigger>
              <SelectContent>{["Low", "Medium", "High", "Critical"].map((s) => <SelectItem key={s} value={s}>{s}</SelectItem>)}</SelectContent>
            </Select>
          </div>
          <Textarea data-testid="incident-desc" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} rows={2} placeholder="Describe what happened…" />
          <button data-testid="incident-submit" disabled={busy || !form.title} onClick={submit} className="rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-60">Log incident</button>
        </div>
      )}

      <div className="mt-4 space-y-2">
        {incidents.length === 0 && <p className="py-6 text-center text-sm text-slate-400">No incidents logged for this tool.</p>}
        {incidents.map((i) => (
          <div key={i.incident_id} className="rounded-md border border-slate-200 p-3" data-testid="incident-row">
            <div className="flex items-center justify-between">
              <p className="font-medium text-slate-800">{i.title}</p>
              <StatusBadge status={i.status} />
            </div>
            <p className="text-xs text-slate-500">{i.type} · {i.severity} · {fmtDate(i.created_at)}</p>
            {i.description && <p className="mt-1 text-sm text-slate-600">{i.description}</p>}
          </div>
        ))}
      </div>
    </Card>
  );
}

function ReviewsTab({ reviews, onDone }) {
  const [completing, setCompleting] = useState(null);
  const [form, setForm] = useState({ still_in_use: true, use_case_changed: false, vendor_material_updates: false, data_handling_unchanged: true, notes: "" });

  const submit = async (reviewId) => {
    await api.post(`/reviews/${reviewId}/complete`, form);
    toast.success("Review completed");
    setCompleting(null); onDone();
  };

  return (
    <Card className="p-6">
      <h3 className="font-display text-base font-semibold text-slate-900">Periodic Reviews</h3>
      <p className="text-xs text-slate-500">Recurring verification that this tool is still in use, unchanged, and compliant.</p>
      <div className="mt-4 space-y-2">
        {reviews.length === 0 && <p className="py-6 text-center text-sm text-slate-400">No reviews scheduled yet.</p>}
        {reviews.map((r) => (
          <div key={r.review_id} className="rounded-md border border-slate-200 p-3" data-testid="review-row">
            <div className="flex items-center justify-between">
              <p className="text-sm text-slate-700">Due {fmtDate(r.due_date)}</p>
              <div className="flex items-center gap-2">
                <StatusBadge status={r.status} />
                {r.status !== "completed" && (
                  <button data-testid={`complete-review-${r.review_id}`} onClick={() => setCompleting(completing === r.review_id ? null : r.review_id)} className="rounded-md border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50">Complete</button>
                )}
              </div>
            </div>
            {r.completed_at && <p className="text-xs text-slate-400">Completed {fmtDate(r.completed_at)} by {r.completed_by_name}</p>}
            {completing === r.review_id && (
              <div className="mt-3 space-y-2 border-t border-slate-100 pt-3 text-sm">
                {[["still_in_use", "Still in use"], ["use_case_changed", "Use case has changed"], ["vendor_material_updates", "Vendor made material model updates"], ["data_handling_unchanged", "Data handling unchanged"]].map(([k, label]) => (
                  <label key={k} className="flex items-center gap-2.5 text-slate-700">
                    <Checkbox checked={form[k]} onCheckedChange={(c) => setForm({ ...form, [k]: !!c })} /> {label}
                  </label>
                ))}
                <Textarea value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} rows={2} placeholder="Review notes…" />
                <button data-testid={`submit-review-${r.review_id}`} onClick={() => submit(r.review_id)} className="rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700">Submit review</button>
              </div>
            )}
          </div>
        ))}
      </div>
    </Card>
  );
}
