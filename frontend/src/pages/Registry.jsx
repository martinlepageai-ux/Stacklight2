import { useEffect, useState, useCallback } from "react";
import { useNavigate } from "react-router-dom";
import api, { downloadFile } from "@/lib/api";
import { PageHeader, Card, Spinner, EmptyState } from "@/components/Primitives";
import { RiskBadge, StatusBadge } from "@/components/Badges";
import { fmtDate } from "@/lib/meta";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Database, Search, Download, Plus, FileSpreadsheet } from "lucide-react";
import { toast } from "sonner";

export default function Registry() {
  const navigate = useNavigate();
  const [tools, setTools] = useState(null);
  const [search, setSearch] = useState("");
  const [tier, setTier] = useState("all");
  const [status, setStatus] = useState("all");

  const load = useCallback(async () => {
    const params = {};
    if (search) params.search = search;
    if (tier !== "all") params.tier = tier;
    if (status !== "all") params.status = status;
    const { data } = await api.get("/tools", { params });
    setTools(data);
  }, [search, tier, status]);

  useEffect(() => { const t = setTimeout(load, 250); return () => clearTimeout(t); }, [load]);

  const exportCsv = async () => { await downloadFile("/export/csv", "stacklight_inventory.csv"); toast.success("CSV exported"); };
  const exportPdf = async () => { await downloadFile("/export/pdf", "stacklight_governance_summary.pdf"); toast.success("PDF exported"); };

  return (
    <div>
      <PageHeader title="AI Use Registry" subtitle="The authoritative inventory of every AI tool and use case in your organization.">
        <button data-testid="export-csv-btn" onClick={exportCsv} className="inline-flex items-center gap-2 rounded-md border border-slate-200 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50">
          <FileSpreadsheet className="h-4 w-4" /> CSV
        </button>
        <button data-testid="export-pdf-btn" onClick={exportPdf} className="inline-flex items-center gap-2 rounded-md border border-slate-200 bg-white px-3.5 py-2 text-sm font-medium text-slate-700 transition-colors hover:bg-slate-50">
          <Download className="h-4 w-4" /> PDF
        </button>
        <button data-testid="registry-register-btn" onClick={() => navigate("/intake")} className="inline-flex items-center gap-2 rounded-md bg-blue-600 px-3.5 py-2 text-sm font-medium text-white transition-colors hover:bg-blue-700">
          <Plus className="h-4 w-4" /> Register
        </button>
      </PageHeader>

      <Card className="mb-4 flex flex-col gap-3 p-4 sm:flex-row sm:items-center">
        <div className="relative flex-1">
          <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400" />
          <Input data-testid="registry-search" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Search by tool or vendor…" className="pl-9" />
        </div>
        <Select value={tier} onValueChange={setTier}>
          <SelectTrigger data-testid="filter-tier" className="w-full sm:w-44"><SelectValue placeholder="Risk tier" /></SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All risk tiers</SelectItem>
            <SelectItem value="Low">Low</SelectItem>
            <SelectItem value="Medium">Medium</SelectItem>
            <SelectItem value="High">High</SelectItem>
            <SelectItem value="Prohibited">Prohibited</SelectItem>
          </SelectContent>
        </Select>
        <Select value={status} onValueChange={setStatus}>
          <SelectTrigger data-testid="filter-status" className="w-full sm:w-48"><SelectValue placeholder="Status" /></SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All statuses</SelectItem>
            <SelectItem value="approved">Approved</SelectItem>
            <SelectItem value="pending_review">Pending Review</SelectItem>
            <SelectItem value="changes_requested">Changes Requested</SelectItem>
            <SelectItem value="declined">Declined</SelectItem>
            <SelectItem value="suspended">Suspended</SelectItem>
          </SelectContent>
        </Select>
      </Card>

      {!tools ? <Spinner /> : tools.length === 0 ? (
        <EmptyState icon={Database} title="No tools found" desc="Register an AI tool or adjust your filters to see results." action="Register a tool" to="/intake" testId="registry-empty-btn" />
      ) : (
        <Card className="overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-slate-200 bg-slate-50/60 text-left">
                  {["Tool", "Vendor", "Risk", "Status", "Business Unit", "Registered", "Last Reviewed"].map((h) => (
                    <th key={h} className="px-4 py-3 text-xs font-semibold uppercase tracking-wide text-slate-500">{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {tools.map((t) => (
                  <tr key={t.tool_id} data-testid={`tool-row-${t.tool_id}`} onClick={() => navigate(`/tools/${t.tool_id}`)} className="cursor-pointer border-b border-slate-100 transition-colors hover:bg-slate-50 last:border-0">
                    <td className="px-4 py-3">
                      <p className="font-medium text-slate-900">{t.name}</p>
                      <p className="text-xs text-slate-400">{t.use_case_category}</p>
                    </td>
                    <td className="px-4 py-3 text-slate-600">{t.vendor}</td>
                    <td className="px-4 py-3"><RiskBadge tier={t.risk_tier} /></td>
                    <td className="px-4 py-3"><StatusBadge status={t.status} /></td>
                    <td className="px-4 py-3 text-slate-600">{t.business_unit || "—"}</td>
                    <td className="px-4 py-3 font-mono-data text-xs text-slate-500">{fmtDate(t.created_at)}</td>
                    <td className="px-4 py-3 font-mono-data text-xs text-slate-500">{fmtDate(t.last_reviewed_at)}</td>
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
