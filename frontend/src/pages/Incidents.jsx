import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import api, { apiError } from "@/lib/api";
import { PageHeader, Card, Spinner, EmptyState } from "@/components/Primitives";
import { StatusBadge } from "@/components/Badges";
import { fmtDate, fmtDateTime } from "@/lib/meta";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger, DialogFooter } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { AlertTriangle, Plus, Loader2 } from "lucide-react";
import { toast } from "sonner";

const SEV_COLOR = { Low: "text-slate-600", Medium: "text-amber-600", High: "text-rose-600", Critical: "text-rose-700" };

export default function Incidents() {
  const navigate = useNavigate();
  const [incidents, setIncidents] = useState(null);
  const [tools, setTools] = useState([]);
  const [open, setOpen] = useState(false);
  const [detail, setDetail] = useState(null);

  const load = () => api.get("/incidents").then((r) => setIncidents(r.data)).catch(() => {});
  useEffect(() => { load(); api.get("/tools").then((r) => setTools(r.data)).catch(() => {}); }, []);

  return (
    <div>
      <PageHeader title="Incident Log" subtitle="AI-related issues linked to tools, with a documented response workflow.">
        <Dialog open={open} onOpenChange={setOpen}>
          <DialogTrigger asChild>
            <button data-testid="new-incident-btn" className="inline-flex items-center gap-2 rounded-md bg-blue-600 px-3.5 py-2 text-sm font-medium text-white transition-colors hover:bg-blue-700"><Plus className="h-4 w-4" /> Log incident</button>
          </DialogTrigger>
          <IncidentForm tools={tools} onCreated={() => { setOpen(false); load(); }} />
        </Dialog>
      </PageHeader>

      {!incidents ? <Spinner /> : incidents.length === 0 ? (
        <EmptyState icon={AlertTriangle} title="No incidents logged" desc="Log AI-related issues — unexpected outputs, data violations, shadow-AI discoveries — to build a documented response trail." action="Log incident" onClick={() => setOpen(true)} testId="incidents-empty-btn" />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50/60 text-left">
                  {["Incident", "Tool", "Type", "Severity", "Status", "Logged"].map((h) => (
                    <th key={h} className="px-4 py-3 text-xs font-semibold uppercase tracking-wide text-slate-500">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {incidents.map((i) => (
                  <tr key={i.incident_id} data-testid={`incident-row-${i.incident_id}`} onClick={() => setDetail(i)} className="cursor-pointer border-b border-slate-100 transition-colors hover:bg-slate-50 last:border-0">
                    <td className="px-4 py-3 font-medium text-slate-900">{i.title}</td>
                    <td className="px-4 py-3 text-slate-600">{i.tool_name || <span className="text-slate-400">Unregistered</span>}</td>
                    <td className="px-4 py-3 text-slate-600">{i.type}</td>
                    <td className={`px-4 py-3 font-medium ${SEV_COLOR[i.severity]}`}>{i.severity}</td>
                    <td className="px-4 py-3"><StatusBadge status={i.status} /></td>
                    <td className="px-4 py-3 font-mono-data text-xs text-slate-500">{fmtDate(i.created_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}

      <Dialog open={!!detail} onOpenChange={(o) => !o && setDetail(null)}>
        <DialogContent className="sm:max-w-lg">
          {detail && <IncidentDetail incident={detail} onDone={() => { load(); setDetail(null); }} />}
        </DialogContent>
      </Dialog>
    </div>
  );
}

function IncidentForm({ tools, onCreated }) {
  const [form, setForm] = useState({ title: "", tool_id: "none", type: "Unauthorized use", severity: "High", description: "" });
  const [busy, setBusy] = useState(false);
  const submit = async () => {
    setBusy(true);
    try {
      await api.post("/incidents", { ...form, tool_id: form.tool_id === "none" ? null : form.tool_id });
      toast.success("Incident logged");
      onCreated();
    } catch (err) { toast.error(apiError(err)); } finally { setBusy(false); }
  };
  return (
    <DialogContent className="sm:max-w-lg">
      <DialogHeader><DialogTitle>Log an Incident</DialogTitle></DialogHeader>
      <div className="space-y-3">
        <Input data-testid="org-incident-title" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} placeholder="Incident title *" />
        <Select value={form.tool_id} onValueChange={(v) => setForm({ ...form, tool_id: v })}>
          <SelectTrigger data-testid="org-incident-tool"><SelectValue placeholder="Linked tool" /></SelectTrigger>
          <SelectContent>
            <SelectItem value="none">Unregistered / shadow AI tool</SelectItem>
            {tools.map((t) => <SelectItem key={t.tool_id} value={t.tool_id}>{t.name}</SelectItem>)}
          </SelectContent>
        </Select>
        <div className="grid grid-cols-2 gap-3">
          <Select value={form.type} onValueChange={(v) => setForm({ ...form, type: v })}>
            <SelectTrigger data-testid="org-incident-type"><SelectValue /></SelectTrigger>
            <SelectContent>{["Unexpected output", "Data handling violation", "User complaint", "Vendor security event", "Unauthorized use"].map((t) => <SelectItem key={t} value={t}>{t}</SelectItem>)}</SelectContent>
          </Select>
          <Select value={form.severity} onValueChange={(v) => setForm({ ...form, severity: v })}>
            <SelectTrigger data-testid="org-incident-severity"><SelectValue /></SelectTrigger>
            <SelectContent>{["Low", "Medium", "High", "Critical"].map((s) => <SelectItem key={s} value={s}>{s}</SelectItem>)}</SelectContent>
          </Select>
        </div>
        <Textarea data-testid="org-incident-desc" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} rows={3} placeholder="Describe the incident…" />
      </div>
      <DialogFooter>
        <button data-testid="org-incident-submit" disabled={busy || !form.title} onClick={submit} className="inline-flex items-center gap-2 rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-60">
          {busy && <Loader2 className="h-4 w-4 animate-spin" />} Log incident
        </button>
      </DialogFooter>
    </DialogContent>
  );
}

function IncidentDetail({ incident, onDone }) {
  const [action, setAction] = useState("");
  const [status, setStatus] = useState(incident.status === "open" ? "investigating" : incident.status);
  const [busy, setBusy] = useState(false);
  const submit = async () => {
    setBusy(true);
    try { await api.patch(`/incidents/${incident.incident_id}`, { action, status }); toast.success("Response added"); onDone(); }
    catch (err) { toast.error(apiError(err)); } finally { setBusy(false); }
  };
  return (
    <>
      <DialogHeader>
        <DialogTitle className="flex items-center justify-between"><span>{incident.title}</span><StatusBadge status={incident.status} /></DialogTitle>
      </DialogHeader>
      <div className="space-y-3 text-sm">
        <p className="text-slate-600">{incident.type} · {incident.severity} · {incident.tool_name || "Unregistered tool"}</p>
        <p className="text-slate-700">{incident.description}</p>
        {(incident.responses || []).length > 0 && (
          <div className="rounded-md border border-slate-100 bg-slate-50 p-3">
            <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-slate-500">Response history</p>
            <ul className="space-y-2">
              {incident.responses.map((r, i) => (
                <li key={i} className="text-sm text-slate-700"><span className="text-slate-400">{fmtDateTime(r.at)} · {r.by}:</span> {r.action}</li>
              ))}
            </ul>
          </div>
        )}
        <div className="space-y-2 border-t border-slate-100 pt-3">
          <Textarea data-testid="incident-action" value={action} onChange={(e) => setAction(e.target.value)} rows={2} placeholder="Add response action…" />
          <div className="flex items-center gap-2">
            <Select value={status} onValueChange={setStatus}>
              <SelectTrigger data-testid="incident-status" className="w-44"><SelectValue /></SelectTrigger>
              <SelectContent>{["open", "investigating", "resolved"].map((s) => <SelectItem key={s} value={s}>{s}</SelectItem>)}</SelectContent>
            </Select>
            <button data-testid="incident-response-submit" disabled={busy || !action} onClick={submit} className="rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-60">Save</button>
          </div>
        </div>
      </div>
    </>
  );
}
