import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import api from "@/lib/api";
import { PageHeader, Card, Spinner, EmptyState } from "@/components/Primitives";
import { StatusBadge } from "@/components/Badges";
import { fmtDate } from "@/lib/meta";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter } from "@/components/ui/dialog";
import { Checkbox } from "@/components/ui/checkbox";
import { Textarea } from "@/components/ui/textarea";
import { CalendarClock, ArrowRight } from "lucide-react";
import { toast } from "sonner";

export default function Reviews() {
  const navigate = useNavigate();
  const [reviews, setReviews] = useState(null);
  const [active, setActive] = useState(null);

  const load = () => api.get("/reviews").then((r) => setReviews(r.data)).catch(() => {});
  useEffect(() => { load(); }, []);

  if (!reviews) return <Spinner />;
  const pending = reviews.filter((r) => r.status !== "completed");
  const done = reviews.filter((r) => r.status === "completed");

  return (
    <div>
      <PageHeader title="Periodic Reviews" subtitle="Recurring verification that registered tools remain in use, unchanged, and compliant." />

      {reviews.length === 0 ? (
        <EmptyState icon={CalendarClock} title="No reviews scheduled" desc="Reviews are scheduled automatically when a tool is approved, on your organization's review cadence." />
      ) : (
        <div className="space-y-4">
          <Card className="overflow-hidden">
            <div className="border-b border-slate-200 bg-slate-50/60 px-4 py-2.5 text-xs font-semibold uppercase tracking-wide text-slate-500">Open reviews ({pending.length})</div>
            {pending.length === 0 ? <p className="px-4 py-6 text-center text-sm text-slate-400">No open reviews.</p> : (
              <table className="w-full text-sm">
                <tbody>
                  {pending.map((r) => (
                    <tr key={r.review_id} data-testid={`review-row-${r.review_id}`} className="border-b border-slate-100 last:border-0 hover:bg-slate-50">
                      <td className="cursor-pointer px-4 py-3 font-medium text-slate-900" onClick={() => navigate(`/tools/${r.tool_id}`)}>{r.tool_name}</td>
                      <td className="px-4 py-3 font-mono-data text-xs text-slate-500">Due {fmtDate(r.due_date)}</td>
                      <td className="px-4 py-3"><StatusBadge status={r.status} /></td>
                      <td className="px-4 py-3 text-right">
                        <button data-testid={`complete-${r.review_id}`} onClick={() => setActive(r)} className="rounded-md border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50">Complete review</button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </Card>

          {done.length > 0 && (
            <Card className="overflow-hidden">
              <div className="border-b border-slate-200 bg-slate-50/60 px-4 py-2.5 text-xs font-semibold uppercase tracking-wide text-slate-500">Completed ({done.length})</div>
              <table className="w-full text-sm">
                <tbody>
                  {done.map((r) => (
                    <tr key={r.review_id} className="cursor-pointer border-b border-slate-100 last:border-0 hover:bg-slate-50" onClick={() => navigate(`/tools/${r.tool_id}`)}>
                      <td className="px-4 py-3 font-medium text-slate-900">{r.tool_name}</td>
                      <td className="px-4 py-3 text-xs text-slate-500">Completed {fmtDate(r.completed_at)} by {r.completed_by_name}</td>
                      <td className="px-4 py-3"><StatusBadge status="completed" /></td>
                      <td className="px-4 py-3 text-right"><ArrowRight className="ml-auto h-4 w-4 text-slate-400" /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Card>
          )}
        </div>
      )}

      <Dialog open={!!active} onOpenChange={(o) => !o && setActive(null)}>
        <DialogContent>
          {active && <CompleteForm review={active} onDone={() => { setActive(null); load(); }} />}
        </DialogContent>
      </Dialog>
    </div>
  );
}

function CompleteForm({ review, onDone }) {
  const [form, setForm] = useState({ still_in_use: true, use_case_changed: false, vendor_material_updates: false, data_handling_unchanged: true, notes: "" });
  const submit = async () => { await api.post(`/reviews/${review.review_id}/complete`, form); toast.success("Review completed"); onDone(); };
  return (
    <>
      <DialogHeader><DialogTitle>Periodic Review — {review.tool_name}</DialogTitle></DialogHeader>
      <div className="space-y-2.5 text-sm">
        {[["still_in_use", "Tool is still in use"], ["use_case_changed", "Use case has changed"], ["vendor_material_updates", "Vendor made material model updates"], ["data_handling_unchanged", "Data handling practices unchanged"]].map(([k, label]) => (
          <label key={k} data-testid={`review-check-${k}`} className="flex items-center gap-2.5 text-slate-700">
            <Checkbox checked={form[k]} onCheckedChange={(c) => setForm({ ...form, [k]: !!c })} /> {label}
          </label>
        ))}
        <Textarea data-testid="review-notes" value={form.notes} onChange={(e) => setForm({ ...form, notes: e.target.value })} rows={2} placeholder="Review notes…" />
      </div>
      <DialogFooter>
        <button data-testid="review-complete-submit" onClick={submit} className="rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700">Submit review</button>
      </DialogFooter>
    </>
  );
}
