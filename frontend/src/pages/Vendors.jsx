import { useEffect, useState } from "react";
import api, { apiError } from "@/lib/api";
import { PageHeader, Card, Spinner, EmptyState } from "@/components/Primitives";
import { fmtDate } from "@/lib/meta";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger, DialogFooter } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Building2, Plus, Loader2 } from "lucide-react";
import { toast } from "sonner";

const RATING_COLOR = {
  Strong: "border-emerald-200 bg-emerald-50 text-emerald-700",
  Adequate: "border-blue-200 bg-blue-50 text-blue-700",
  Weak: "border-amber-200 bg-amber-50 text-amber-700",
  Inadequate: "border-rose-200 bg-rose-50 text-rose-700",
};

export default function Vendors() {
  const [vendors, setVendors] = useState(null);
  const [questions, setQuestions] = useState([]);
  const [open, setOpen] = useState(false);
  const [detail, setDetail] = useState(null);

  const load = () => api.get("/vendors").then((r) => setVendors(r.data)).catch(() => {});
  useEffect(() => { load(); api.get("/vendors/questions").then((r) => setQuestions(r.data)).catch(() => {}); }, []);

  return (
    <div>
      <PageHeader title="Vendor Risk Scorecard" subtitle="Structured 12-question assessments — documented third-party due diligence for procurement and legal.">
        <Dialog open={open} onOpenChange={setOpen}>
          <DialogTrigger asChild>
            <button data-testid="new-vendor-btn" className="inline-flex items-center gap-2 rounded-md bg-blue-600 px-3.5 py-2 text-sm font-medium text-white transition-colors hover:bg-blue-700"><Plus className="h-4 w-4" /> New assessment</button>
          </DialogTrigger>
          <VendorForm questions={questions} onCreated={() => { setOpen(false); load(); }} />
        </Dialog>
      </PageHeader>

      {!vendors ? <Spinner /> : vendors.length === 0 ? (
        <EmptyState icon={Building2} title="No vendor assessments yet" desc="Create a structured vendor risk assessment to generate a scored profile you can attach to tool registrations." action="New assessment" onClick={() => setOpen(true)} testId="vendors-empty-btn" />
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {vendors.map((v) => (
            <button key={v.vendor_id} data-testid={`vendor-card-${v.vendor_id}`} onClick={() => setDetail(v)} className="rounded-md border border-slate-200 bg-white p-5 text-left transition-colors hover:border-slate-300 hover:bg-slate-50">
              <div className="flex items-start justify-between">
                <div>
                  <p className="font-display font-semibold text-slate-900">{v.name}</p>
                  <p className="text-xs text-slate-400">Assessed {fmtDate(v.created_at)}</p>
                </div>
                <span className={`rounded-full border px-2.5 py-0.5 text-xs font-medium ${RATING_COLOR[v.rating]}`}>{v.rating}</span>
              </div>
              <div className="mt-4 flex items-end gap-2">
                <span className="font-mono-data text-3xl font-semibold text-slate-900">{v.score}</span>
                <span className="mb-1 text-xs text-slate-400">/ 100 risk score</span>
              </div>
              <div className="mt-2 h-2 overflow-hidden rounded-full bg-slate-100">
                <div className="h-full rounded-full bg-blue-600" style={{ width: `${v.score}%` }} />
              </div>
            </button>
          ))}
        </div>
      )}

      <Dialog open={!!detail} onOpenChange={(o) => !o && setDetail(null)}>
        <DialogContent className="max-h-[85vh] overflow-y-auto sm:max-w-lg">
          {detail && (
            <>
              <DialogHeader>
                <DialogTitle className="flex items-center justify-between">
                  <span>{detail.name}</span>
                  <span className={`rounded-full border px-2.5 py-0.5 text-xs font-medium ${RATING_COLOR[detail.rating]}`}>{detail.rating} · {detail.score}/100</span>
                </DialogTitle>
              </DialogHeader>
              <div className="space-y-2">
                {detail.breakdown.map((b) => (
                  <div key={b.id} className="flex items-start justify-between gap-3 border-b border-slate-100 py-2 text-sm last:border-0">
                    <div>
                      <p className="text-slate-700">{b.question}</p>
                      <p className="text-xs text-slate-400">{b.answer}</p>
                    </div>
                    <span className={`shrink-0 font-mono-data text-xs font-medium ${b.points === 2 ? "text-emerald-600" : b.points === 1 ? "text-amber-600" : "text-rose-600"}`}>{b.points}/2</span>
                  </div>
                ))}
              </div>
            </>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}

function VendorForm({ questions, onCreated }) {
  const [name, setName] = useState("");
  const [website, setWebsite] = useState("");
  const [answers, setAnswers] = useState({});
  const [busy, setBusy] = useState(false);

  const submit = async () => {
    setBusy(true);
    try {
      await api.post("/vendors", { name, website, answers });
      toast.success("Vendor assessment scored");
      onCreated();
    } catch (err) { toast.error(apiError(err)); } finally { setBusy(false); }
  };

  return (
    <DialogContent className="max-h-[85vh] overflow-y-auto sm:max-w-lg">
      <DialogHeader><DialogTitle>New Vendor Assessment</DialogTitle></DialogHeader>
      <div className="space-y-4">
        <Input data-testid="vendor-name" value={name} onChange={(e) => setName(e.target.value)} placeholder="Vendor name *" />
        <Input data-testid="vendor-website" value={website} onChange={(e) => setWebsite(e.target.value)} placeholder="Website (optional)" />
        <div className="space-y-3 border-t border-slate-100 pt-4">
          {questions.map((q) => (
            <div key={q.id} data-testid={`vendor-q-${q.id}`}>
              <p className="mb-1.5 text-sm text-slate-700">{q.question}</p>
              <Select value={answers[q.id] || ""} onValueChange={(v) => setAnswers({ ...answers, [q.id]: v })}>
                <SelectTrigger className="h-9"><SelectValue placeholder="Select…" /></SelectTrigger>
                <SelectContent>{q.options.map((o) => <SelectItem key={o.label} value={o.label}>{o.label}</SelectItem>)}</SelectContent>
              </Select>
            </div>
          ))}
        </div>
      </div>
      <DialogFooter>
        <button data-testid="vendor-submit" disabled={busy || !name} onClick={submit} className="inline-flex items-center gap-2 rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-60">
          {busy && <Loader2 className="h-4 w-4 animate-spin" />} Generate scorecard
        </button>
      </DialogFooter>
    </DialogContent>
  );
}
