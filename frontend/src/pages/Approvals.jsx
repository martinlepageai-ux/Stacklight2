import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import api from "@/lib/api";
import { PageHeader, Card, Spinner, EmptyState } from "@/components/Primitives";
import { RiskBadge, StatusBadge } from "@/components/Badges";
import { fmtDate } from "@/lib/meta";
import { ClipboardCheck, ArrowRight } from "lucide-react";

export default function Approvals() {
  const navigate = useNavigate();
  const [tools, setTools] = useState(null);

  useEffect(() => { api.get("/approvals").then((r) => setTools(r.data)).catch(() => {}); }, []);

  if (!tools) return <Spinner />;

  return (
    <div>
      <PageHeader title="Approval Queue" subtitle="Registrations awaiting reviewer action, routed by risk tier." />
      {tools.length === 0 ? (
        <EmptyState icon={ClipboardCheck} title="Queue is clear" desc="No registrations are awaiting review. Medium and High risk tools route here automatically." />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50/60 text-left">
                  {["Tool", "Vendor", "Risk", "Routing", "Status", "Submitted", ""].map((h) => (
                    <th key={h} className="px-4 py-3 text-xs font-semibold uppercase tracking-wide text-slate-500">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {tools.map((t) => (
                  <tr key={t.tool_id} data-testid={`approval-row-${t.tool_id}`} onClick={() => navigate(`/tools/${t.tool_id}`)} className="cursor-pointer border-b border-slate-100 transition-colors hover:bg-slate-50 last:border-0">
                    <td className="px-4 py-3 font-medium text-slate-900">{t.name}</td>
                    <td className="px-4 py-3 text-slate-600">{t.vendor}</td>
                    <td className="px-4 py-3"><RiskBadge tier={t.risk_tier} /></td>
                    <td className="px-4 py-3 text-xs text-slate-500">{t.risk_tier === "High" ? "Legal & Security sign-off" : "Compliance manager"}</td>
                    <td className="px-4 py-3"><StatusBadge status={t.status} /></td>
                    <td className="px-4 py-3 font-mono-data text-xs text-slate-500">{fmtDate(t.created_at)}</td>
                    <td className="px-4 py-3 text-right"><ArrowRight className="ml-auto h-4 w-4 text-slate-400" /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  );
}
