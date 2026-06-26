import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import api, { apiError } from "@/lib/api";
import { PageHeader, Card, Spinner } from "@/components/Primitives";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Checkbox } from "@/components/ui/checkbox";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { toast } from "sonner";
import { Check, ArrowRight, ArrowLeft, Loader2, ShieldAlert } from "lucide-react";

const STEPS = ["Tool & Use Case", "Data & Decisions", "Prohibited Practices", "Review"];

export default function IntakeForm() {
  const navigate = useNavigate();
  const [options, setOptions] = useState(null);
  const [vendors, setVendors] = useState([]);
  const [step, setStep] = useState(0);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [form, setForm] = useState({
    name: "", vendor: "", vendor_id: null, business_unit: "", user_population: "",
    use_case_category: "", use_case_description: "",
    data_inputs: [], decision_impact: "", human_oversight_level: "", vendor_maturity: "",
    prohibited_practices: [],
  });

  useEffect(() => {
    api.get("/options").then((r) => setOptions(r.data)).catch(() => {});
    api.get("/vendors").then((r) => setVendors(r.data)).catch(() => {});
  }, []);

  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }));
  const toggle = (k, val) => setForm((f) => ({
    ...f, [k]: f[k].includes(val) ? f[k].filter((x) => x !== val) : [...f[k], val],
  }));

  if (!options) return <Spinner />;

  const canNext = () => {
    if (step === 0) return form.name && form.vendor && form.use_case_category;
    if (step === 1) return form.data_inputs.length > 0 && form.decision_impact && form.human_oversight_level && form.vendor_maturity;
    return true;
  };

  const submit = async () => {
    setSubmitting(true); setError("");
    try {
      const { data } = await api.post("/tools", form);
      toast.success(`Registered — scored ${data.risk_tier} risk`);
      navigate(`/tools/${data.tool_id}`);
    } catch (err) {
      setError(apiError(err));
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader title="Register an AI Tool" subtitle="Structured intake. Stacklight auto-scores risk across five dimensions on submission." />

      {/* Stepper */}
      <div className="mb-7 flex items-center">
        {STEPS.map((label, i) => (
          <div key={label} className="flex flex-1 items-center last:flex-none">
            <div className="flex items-center gap-2">
              <span className={`flex h-7 w-7 items-center justify-center rounded-full text-xs font-semibold transition-colors ${
                i < step ? "bg-blue-600 text-white" : i === step ? "border-2 border-blue-600 bg-white text-blue-600" : "border border-slate-300 bg-white text-slate-400"
              }`}>
                {i < step ? <Check className="h-3.5 w-3.5" /> : i + 1}
              </span>
              <span className={`hidden text-sm font-medium sm:block ${i <= step ? "text-slate-900" : "text-slate-400"}`}>{label}</span>
            </div>
            {i < STEPS.length - 1 && <div className={`mx-3 h-px flex-1 ${i < step ? "bg-blue-600" : "bg-slate-200"}`} />}
          </div>
        ))}
      </div>

      <Card className="p-6 sm:p-8">
        {step === 0 && (
          <div className="space-y-5">
            <Field label="Tool name *">
              <Input data-testid="intake-name" value={form.name} onChange={(e) => set("name", e.target.value)} placeholder="e.g. Microsoft Copilot" />
            </Field>
            <div className="grid gap-5 sm:grid-cols-2">
              <Field label="Vendor *">
                <Input data-testid="intake-vendor" value={form.vendor} onChange={(e) => set("vendor", e.target.value)} placeholder="e.g. Microsoft" />
                {vendors.length > 0 && (
                  <Select value={form.vendor_id || "none"} onValueChange={(v) => {
                    if (v === "none") { set("vendor_id", null); return; }
                    const ven = vendors.find((x) => x.vendor_id === v);
                    set("vendor_id", v); if (ven) set("vendor", ven.name);
                  }}>
                    <SelectTrigger data-testid="intake-vendor-link" className="mt-2"><SelectValue placeholder="Link an assessed vendor (optional)" /></SelectTrigger>
                    <SelectContent>
                      <SelectItem value="none">No linked vendor</SelectItem>
                      {vendors.map((v) => <SelectItem key={v.vendor_id} value={v.vendor_id}>{v.name} · {v.rating}</SelectItem>)}
                    </SelectContent>
                  </Select>
                )}
              </Field>
              <Field label="Business unit">
                <Input data-testid="intake-bu" value={form.business_unit} onChange={(e) => set("business_unit", e.target.value)} placeholder="e.g. Lending" />
              </Field>
            </div>
            <Field label="User population">
              <Input data-testid="intake-population" value={form.user_population} onChange={(e) => set("user_population", e.target.value)} placeholder="e.g. 12 underwriters" />
            </Field>
            <Field label="Use case category *">
              <Select value={form.use_case_category} onValueChange={(v) => set("use_case_category", v)}>
                <SelectTrigger data-testid="intake-usecase"><SelectValue placeholder="Select the primary use case" /></SelectTrigger>
                <SelectContent>{options.use_cases.map((u) => <SelectItem key={u} value={u}>{u}</SelectItem>)}</SelectContent>
              </Select>
            </Field>
            <Field label="Use case description">
              <Textarea data-testid="intake-description" value={form.use_case_description} onChange={(e) => set("use_case_description", e.target.value)} placeholder="What will this tool be used for, and how are outputs used?" rows={3} />
            </Field>
          </div>
        )}

        {step === 1 && (
          <div className="space-y-6">
            <div>
              <p className="text-sm font-semibold text-slate-900">What data will the AI receive? *</p>
              <p className="mb-3 text-xs text-slate-500">Select all that apply. Drives the data-sensitivity score.</p>
              <div className="grid gap-2 sm:grid-cols-2">
                {options.data_types.map((d) => (
                  <label key={d} data-testid={`data-${d}`} className={`flex cursor-pointer items-center gap-2.5 rounded-md border p-2.5 text-sm transition-colors ${form.data_inputs.includes(d) ? "border-blue-300 bg-blue-50/60" : "border-slate-200 hover:bg-slate-50"}`}>
                    <Checkbox checked={form.data_inputs.includes(d)} onCheckedChange={() => toggle("data_inputs", d)} />
                    <span className="text-slate-700">{d}</span>
                  </label>
                ))}
              </div>
            </div>
            <Field label="Decision impact *">
              <Select value={form.decision_impact} onValueChange={(v) => set("decision_impact", v)}>
                <SelectTrigger data-testid="intake-decision"><SelectValue placeholder="How are the AI outputs used?" /></SelectTrigger>
                <SelectContent>{options.decision_impacts.map((d) => <SelectItem key={d} value={d}>{d}</SelectItem>)}</SelectContent>
              </Select>
            </Field>
            <div className="grid gap-5 sm:grid-cols-2">
              <Field label="Human oversight *">
                <Select value={form.human_oversight_level} onValueChange={(v) => set("human_oversight_level", v)}>
                  <SelectTrigger data-testid="intake-oversight"><SelectValue placeholder="Level of human review" /></SelectTrigger>
                  <SelectContent>{options.human_oversight_levels.map((d) => <SelectItem key={d} value={d}>{d}</SelectItem>)}</SelectContent>
                </Select>
              </Field>
              <Field label="Vendor governance maturity *">
                <Select value={form.vendor_maturity} onValueChange={(v) => set("vendor_maturity", v)}>
                  <SelectTrigger data-testid="intake-maturity"><SelectValue placeholder="Vendor's security posture" /></SelectTrigger>
                  <SelectContent>{options.vendor_maturity_levels.map((d) => <SelectItem key={d} value={d}>{d}</SelectItem>)}</SelectContent>
                </Select>
              </Field>
            </div>
          </div>
        )}

        {step === 2 && (
          <div>
            <div className="mb-4 flex items-start gap-3 rounded-md border border-amber-200 bg-amber-50 p-4">
              <ShieldAlert className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" strokeWidth={1.75} />
              <p className="text-sm text-amber-800">Check any practice this tool performs. Selecting any item classifies the tool as an <strong>EU AI Act Article 5 prohibited practice</strong> and auto-declines it. Most tools should leave all unchecked.</p>
            </div>
            <div className="space-y-2">
              {options.prohibited_practices.map((p) => (
                <label key={p} data-testid={`prohibited-${p}`} className={`flex cursor-pointer items-center gap-2.5 rounded-md border p-3 text-sm transition-colors ${form.prohibited_practices.includes(p) ? "border-rose-300 bg-rose-50" : "border-slate-200 hover:bg-slate-50"}`}>
                  <Checkbox checked={form.prohibited_practices.includes(p)} onCheckedChange={() => toggle("prohibited_practices", p)} />
                  <span className="text-slate-700">{p}</span>
                </label>
              ))}
            </div>
          </div>
        )}

        {step === 3 && (
          <div className="space-y-4">
            <h3 className="font-display text-lg font-semibold text-slate-900">Review registration</h3>
            <dl className="divide-y divide-slate-100 rounded-md border border-slate-200">
              <Row k="Tool" v={form.name} />
              <Row k="Vendor" v={form.vendor} />
              <Row k="Use case" v={form.use_case_category} />
              <Row k="Business unit" v={form.business_unit || "—"} />
              <Row k="Data inputs" v={form.data_inputs.join(", ") || "—"} />
              <Row k="Decision impact" v={form.decision_impact} />
              <Row k="Human oversight" v={form.human_oversight_level} />
              <Row k="Vendor maturity" v={form.vendor_maturity} />
              <Row k="Prohibited practices" v={form.prohibited_practices.length ? form.prohibited_practices.join(", ") : "None"} />
            </dl>
            <p className="text-sm text-slate-500">On submit, Stacklight computes the risk tier and routes the tool through the appropriate approval path.</p>
            {error && <p data-testid="intake-error" className="text-sm text-rose-600">{error}</p>}
          </div>
        )}

        <div className="mt-8 flex items-center justify-between border-t border-slate-100 pt-5">
          <button data-testid="intake-back" onClick={() => (step === 0 ? navigate(-1) : setStep(step - 1))} className="inline-flex items-center gap-2 rounded-md px-3 py-2 text-sm font-medium text-slate-600 transition-colors hover:bg-slate-100">
            <ArrowLeft className="h-4 w-4" /> {step === 0 ? "Cancel" : "Back"}
          </button>
          {step < STEPS.length - 1 ? (
            <button data-testid="intake-next" disabled={!canNext()} onClick={() => setStep(step + 1)} className="inline-flex items-center gap-2 rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-blue-700 disabled:opacity-50">
              Continue <ArrowRight className="h-4 w-4" />
            </button>
          ) : (
            <button data-testid="intake-submit" disabled={submitting} onClick={submit} className="inline-flex items-center gap-2 rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-blue-700 disabled:opacity-60">
              {submitting && <Loader2 className="h-4 w-4 animate-spin" />} Submit & score
            </button>
          )}
        </div>
      </Card>
    </div>
  );
}

function Field({ label, children }) {
  return (
    <div>
      <Label className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-slate-500">{label}</Label>
      {children}
    </div>
  );
}

function Row({ k, v }) {
  return (
    <div className="flex items-start justify-between gap-4 px-4 py-2.5">
      <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">{k}</dt>
      <dd className="max-w-[60%] text-right text-sm text-slate-800">{v}</dd>
    </div>
  );
}
