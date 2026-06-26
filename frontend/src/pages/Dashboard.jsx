import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import api, { downloadFile } from "@/lib/api";
import { PageHeader, StatCard, Card, Spinner, EmptyState } from "@/components/Primitives";
import { RISK_TIER, fmtDateTime } from "@/lib/meta";
import { PieChart, Pie, Cell, ResponsiveContainer, Tooltip } from "recharts";
import { Plus, Database, ClipboardCheck, AlertTriangle, CalendarClock, Download, Activity, ShieldAlert } from "lucide-react";
import { useAuth } from "@/context/AuthContext";

const EVENT_ICON = {
  registration: Database, approval: ClipboardCheck, incident: AlertTriangle,
  review: CalendarClock, evidence: ShieldAlert, status: Activity,
};

export default function Dashboard() {
  const navigate = useNavigate();
  const { organization } = useAuth();
  const [data, setData] = useState(null);

  useEffect(() => { api.get("/dashboard").then((r) => setData(r.data)).catch(() => {}); }, []);

  if (!data) return <Spinner />;

  const pieData = Object.entries(data.tiers)
    .filter(([, v]) => v > 0)
    .map(([k, v]) => ({ name: k, value: v, color: RISK_TIER[k]?.chart || "#64748b" }));

  const exportPdf = () => {
    downloadFile("/export/pdf", "stacklight_governance_summary.pdf");
  };

  return (
    <div>
      <PageHeader title={`Welcome, ${organization?.name || ""}`} subtitle="Your live AI governance posture and pending actions.">
        <button data-testid="dashboard-export-btn" onClick={exportPdf} className="inline-flex items-center gap-2 rounded-md border border-slate-200 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50">
          <Download className="h-4 w-4" /> Audit summary
        </button>
        <button data-testid="dashboard-register-btn" onClick={() => navigate("/intake")} className="inline-flex items-center gap-2 rounded-md bg-blue-600 px-3.5 py-2 text-sm font-medium text-white transition-colors hover:bg-blue-700">
          <Plus className="h-4 w-4" /> Register AI Tool
        </button>
      </PageHeader>

      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <StatCard testId="stat-total" label="Registered Tools" value={data.total} sub="across all business units" />
        <StatCard testId="stat-approved" label="Approved" value={data.approved} accent="text-emerald-600" />
        <StatCard testId="stat-pending" label="Pending Actions" value={data.pending} accent="text-blue-600" sub="awaiting review" />
        <StatCard testId="stat-highrisk" label="High-Risk Systems" value={data.high_risk} accent="text-rose-600" sub="EU AI Act Annex III" />
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        {/* Risk distribution */}
        <Card className="p-6 lg:col-span-1">
          <h3 className="font-display text-base font-semibold text-slate-900">Risk Tier Distribution</h3>
          {pieData.length === 0 ? (
            <p className="py-10 text-center text-sm text-slate-400">No tools registered yet.</p>
          ) : (
            <>
              <div className="relative mx-auto mt-4 h-48 w-48">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie data={pieData} dataKey="value" innerRadius={58} outerRadius={84} paddingAngle={2} stroke="none">
                      {pieData.map((d) => <Cell key={d.name} fill={d.color} />)}
                    </Pie>
                    <Tooltip contentStyle={{ borderRadius: 6, border: "1px solid #e2e8f0", fontSize: 12 }} />
                  </PieChart>
                </ResponsiveContainer>
                <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center">
                  <span className="font-mono-data text-2xl font-semibold text-slate-900">{data.total}</span>
                  <span className="text-[10px] uppercase tracking-wide text-slate-400">tools</span>
                </div>
              </div>
              <div className="mt-5 space-y-2">
                {Object.entries(data.tiers).map(([k, v]) => (
                  <div key={k} className="flex items-center justify-between text-sm">
                    <span className="flex items-center gap-2 text-slate-600">
                      <span className={`h-2.5 w-2.5 rounded-full ${RISK_TIER[k]?.dot}`} /> {k}
                    </span>
                    <span className="font-mono-data font-medium text-slate-900">{v}</span>
                  </div>
                ))}
              </div>
            </>
          )}
        </Card>

        {/* Action queue + activity */}
        <div className="space-y-4 lg:col-span-2">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <ActionTile label="Pending approvals" value={data.pending} icon={ClipboardCheck} color="text-blue-600" onClick={() => navigate("/approvals")} testId="tile-approvals" />
            <ActionTile label="Reviews due" value={data.review_due} icon={CalendarClock} color="text-amber-600" onClick={() => navigate("/reviews")} testId="tile-reviews" />
            <ActionTile label="Open incidents" value={data.open_incidents} icon={AlertTriangle} color="text-rose-600" onClick={() => navigate("/incidents")} testId="tile-incidents" />
          </div>

          <Card className="p-6">
            <h3 className="font-display text-base font-semibold text-slate-900">Recent Activity</h3>
            {data.recent_events.length === 0 ? (
              <p className="py-8 text-center text-sm text-slate-400">Activity will appear here as your team registers and reviews tools.</p>
            ) : (
              <ul className="mt-4 space-y-3">
                {data.recent_events.map((e) => {
                  const Icon = EVENT_ICON[e.type] || Activity;
                  return (
                    <li key={e.event_id} className="flex items-start gap-3" data-testid="activity-item">
                      <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-slate-100 text-slate-500">
                        <Icon className="h-3.5 w-3.5" strokeWidth={1.75} />
                      </div>
                      <div className="min-w-0">
                        <p className="text-sm text-slate-700">{e.description}</p>
                        <p className="text-xs text-slate-400">{e.actor_name} · {fmtDateTime(e.created_at)}</p>
                      </div>
                    </li>
                  );
                })}
              </ul>
            )}
          </Card>
        </div>
      </div>

      {data.total === 0 && (
        <div className="mt-4">
          <EmptyState icon={Database} title="Start your AI inventory" desc="Register your first AI tool to generate an auto-scored risk assessment and begin building your audit-ready evidence chain." action="Register your first tool" to="/intake" testId="empty-register-btn" />
        </div>
      )}
    </div>
  );
}

function ActionTile({ label, value, icon: Icon, color, onClick, testId }) {
  return (
    <button onClick={onClick} data-testid={testId} className="group flex items-center justify-between rounded-md border border-slate-200 bg-white p-4 text-left transition-colors hover:border-slate-300 hover:bg-slate-50">
      <div>
        <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">{label}</p>
        <p className={`mt-1 font-mono-data text-2xl font-semibold ${value > 0 ? color : "text-slate-300"}`}>{value}</p>
      </div>
      <Icon className={`h-5 w-5 ${value > 0 ? color : "text-slate-300"}`} strokeWidth={1.75} />
    </button>
  );
}
