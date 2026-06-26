import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import api, { downloadFile } from "@/lib/api";
import { PageHeader, Card, Spinner, StatCard } from "@/components/Primitives";
import { Progress } from "@/components/ui/progress";
import { ShieldCheck, Download, ArrowRight } from "lucide-react";
import { toast } from "sonner";

const EU_COLOR = {
  "Prohibited": "text-slate-800 bg-slate-100 border-slate-300",
  "High-risk (Annex III)": "text-rose-700 bg-rose-50 border-rose-200",
  "Limited risk (transparency)": "text-amber-700 bg-amber-50 border-amber-200",
  "Minimal risk": "text-emerald-700 bg-emerald-50 border-emerald-200",
};

export default function RegulatoryPosture() {
  const navigate = useNavigate();
  const [data, setData] = useState(null);

  useEffect(() => { api.get("/regulatory/posture").then((r) => setData(r.data)).catch(() => {}); }, []);
  if (!data) return <Spinner />;

  const artPct = data.article_total ? Math.round((data.article_documented / data.article_total) * 100) : 0;
  const nistTotal = Object.values(data.nist_counts).reduce((a, b) => a + b, 0) || 1;

  return (
    <div>
      <PageHeader title="Regulatory Posture" subtitle="Live evidence status across your AI portfolio. Not a compliance determination — an evidence posture.">
        <button data-testid="posture-export-btn" onClick={async () => { await downloadFile("/export/pdf", "stacklight_governance_summary.pdf"); toast.success("Exported"); }} className="inline-flex items-center gap-2 rounded-md border border-slate-200 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50">
          <Download className="h-4 w-4" /> Export summary
        </button>
      </PageHeader>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard label="In-scope tools" value={data.total_in_scope} />
        <StatCard label="High-risk systems" value={data.high_risk_tools.length} accent="text-rose-600" sub="EU AI Act Annex III" />
        <StatCard label="Art. 9–15 documented" value={`${artPct}%`} accent="text-blue-600" sub={`${data.article_documented}/${data.article_total} requirements`} />
        <StatCard label="Sectoral flags" value={data.sectoral.hipaa + data.sectoral.ll144 + data.sectoral.financial_services} accent="text-amber-600" />
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <Card className="p-6">
          <h3 className="font-display text-base font-semibold text-slate-900">EU AI Act Classification</h3>
          <div className="mt-4 space-y-2.5">
            {Object.entries(data.eu_counts).map(([cat, count]) => (
              <div key={cat} className="flex items-center justify-between rounded-md border border-slate-100 px-3 py-2.5" data-testid={`eu-cat-${cat}`}>
                <span className={`rounded-full border px-2.5 py-0.5 text-xs font-medium ${EU_COLOR[cat] || "border-slate-200 bg-slate-50 text-slate-700"}`}>{cat}</span>
                <span className="font-mono-data text-lg font-semibold text-slate-900">{count}</span>
              </div>
            ))}
          </div>
          <div className="mt-5">
            <div className="mb-1.5 flex items-center justify-between text-sm">
              <span className="text-slate-600">High-risk documentation progress</span>
              <span className="font-mono-data text-slate-900">{artPct}%</span>
            </div>
            <Progress value={artPct} className="h-2" />
          </div>
        </Card>

        <Card className="p-6">
          <h3 className="font-display text-base font-semibold text-slate-900">NIST AI RMF Profile Completion</h3>
          <p className="text-xs text-slate-500">Across Govern · Map · Measure · Manage for all in-scope tools.</p>
          <div className="mt-4 space-y-3">
            {[["documented", "Documented", "bg-emerald-500"], ["in_progress", "In progress", "bg-amber-500"], ["outstanding", "Outstanding", "bg-slate-300"]].map(([k, label, color]) => (
              <div key={k}>
                <div className="mb-1 flex items-center justify-between text-sm">
                  <span className="text-slate-600">{label}</span>
                  <span className="font-mono-data text-slate-900">{data.nist_counts[k] || 0}</span>
                </div>
                <div className="h-2 overflow-hidden rounded-full bg-slate-100">
                  <div className={`h-full rounded-full ${color}`} style={{ width: `${((data.nist_counts[k] || 0) / nistTotal) * 100}%` }} />
                </div>
              </div>
            ))}
          </div>
          <div className="mt-5 grid grid-cols-3 gap-3">
            <SectoralCard label="HIPAA" count={data.sectoral.hipaa} />
            <SectoralCard label="LL144" count={data.sectoral.ll144} />
            <SectoralCard label="FS / DORA" count={data.sectoral.financial_services} />
          </div>
        </Card>
      </div>

      <Card className="mt-4 p-6">
        <h3 className="font-display text-base font-semibold text-slate-900">High-Risk Systems (EU AI Act Annex III)</h3>
        {data.high_risk_tools.length === 0 ? (
          <p className="py-6 text-center text-sm text-slate-400">No high-risk systems in your current portfolio.</p>
        ) : (
          <div className="mt-3 space-y-2">
            {data.high_risk_tools.map((t) => (
              <button key={t.tool_id} data-testid={`highrisk-${t.tool_id}`} onClick={() => navigate(`/tools/${t.tool_id}`)} className="flex w-full items-center justify-between rounded-md border border-slate-200 p-3.5 text-left transition-colors hover:bg-slate-50">
                <div>
                  <p className="font-medium text-slate-900">{t.name}</p>
                  <p className="text-xs text-slate-500">{t.annex_area}</p>
                </div>
                <div className="flex items-center gap-4">
                  <div className="text-right">
                    <p className="font-mono-data text-sm font-semibold text-slate-900">{t.articles_documented}/{t.articles_total}</p>
                    <p className="text-[10px] uppercase tracking-wide text-slate-400">articles documented</p>
                  </div>
                  <ArrowRight className="h-4 w-4 text-slate-400" />
                </div>
              </button>
            ))}
          </div>
        )}
      </Card>
    </div>
  );
}

function SectoralCard({ label, count }) {
  return (
    <div className="rounded-md border border-slate-200 p-3 text-center">
      <p className={`font-mono-data text-xl font-semibold ${count > 0 ? "text-amber-600" : "text-slate-300"}`}>{count}</p>
      <p className="text-[10px] uppercase tracking-wide text-slate-500">{label}</p>
    </div>
  );
}
