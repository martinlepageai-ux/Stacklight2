import { useEffect, useState } from "react";
import api, { apiError } from "@/lib/api";
import { useAuth } from "@/context/AuthContext";
import { PageHeader, Card, Spinner } from "@/components/Primitives";
import { ROLE_LABEL, fmtDate } from "@/lib/meta";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { UserPlus, Copy, Trash2, Check, Loader2 } from "lucide-react";
import { toast } from "sonner";

export default function Team() {
  const { user, organization, refresh } = useAuth();
  const [data, setData] = useState(null);
  const isAdmin = user?.role === "admin";

  const load = () => api.get("/team").then((r) => setData(r.data)).catch(() => {});
  useEffect(() => { load(); }, []);

  if (!data) return <Spinner />;

  return (
    <div>
      <PageHeader title="Team & Settings" subtitle="Manage members, invites, and organization governance settings." />

      <div className="grid gap-4 lg:grid-cols-3">
        <div className="space-y-4 lg:col-span-2">
          {isAdmin && <InviteCard onInvited={load} />}

          <Card className="overflow-hidden">
            <div className="border-b border-slate-200 bg-slate-50/60 px-4 py-2.5 text-xs font-semibold uppercase tracking-wide text-slate-500">Members ({data.members.length})</div>
            <table className="w-full text-sm">
              <tbody>
                {data.members.map((m) => (
                  <tr key={m.user_id} data-testid={`member-${m.user_id}`} className="border-b border-slate-100 last:border-0">
                    <td className="px-4 py-3">
                      <p className="font-medium text-slate-900">{m.name}</p>
                      <p className="text-xs text-slate-400">{m.email}</p>
                    </td>
                    <td className="px-4 py-3"><span className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-0.5 text-xs font-medium text-slate-700">{ROLE_LABEL[m.role] || m.role}</span></td>
                    <td className="px-4 py-3 text-xs text-slate-400">{m.auth_provider === "google" ? "Google" : "Email"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>

          {data.invites.length > 0 && (
            <Card className="overflow-hidden">
              <div className="border-b border-slate-200 bg-slate-50/60 px-4 py-2.5 text-xs font-semibold uppercase tracking-wide text-slate-500">Pending invites ({data.invites.length})</div>
              {data.invites.map((inv) => (
                <InviteRow key={inv.invite_id} inv={inv} isAdmin={isAdmin} onChange={load} />
              ))}
            </Card>
          )}
        </div>

        <div>
          <OrgSettings org={organization} isAdmin={isAdmin} onSaved={refresh} />
        </div>
      </div>
    </div>
  );
}

function InviteCard({ onInvited }) {
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("business_user");
  const [busy, setBusy] = useState(false);
  const invite = async () => {
    setBusy(true);
    try {
      const { data } = await api.post("/team/invite", { email, role });
      toast.success("Invite created");
      setEmail(""); onInvited();
      const link = `${window.location.origin}/register?invite=${data.token}`;
      navigator.clipboard?.writeText(link);
      toast.message("Invite link copied to clipboard");
    } catch (err) { toast.error(apiError(err)); } finally { setBusy(false); }
  };
  return (
    <Card className="p-5">
      <h3 className="font-display text-base font-semibold text-slate-900">Invite a team member</h3>
      <p className="text-xs text-slate-500">An invite link is generated and copied to your clipboard.</p>
      <div className="mt-4 flex flex-col gap-3 sm:flex-row">
        <Input data-testid="invite-email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} placeholder="colleague@company.com" className="flex-1" />
        <Select value={role} onValueChange={setRole}>
          <SelectTrigger data-testid="invite-role" className="sm:w-52"><SelectValue /></SelectTrigger>
          <SelectContent>
            {Object.entries(ROLE_LABEL).map(([k, v]) => <SelectItem key={k} value={k}>{v}</SelectItem>)}
          </SelectContent>
        </Select>
        <button data-testid="invite-submit" disabled={busy || !email} onClick={invite} className="inline-flex items-center justify-center gap-2 rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-60">
          {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <UserPlus className="h-4 w-4" />} Invite
        </button>
      </div>
    </Card>
  );
}

function InviteRow({ inv, isAdmin, onChange }) {
  const [copied, setCopied] = useState(false);
  const link = `${window.location.origin}/register?invite=${inv.token}`;
  const copy = () => { navigator.clipboard?.writeText(link); setCopied(true); toast.success("Link copied"); setTimeout(() => setCopied(false), 1500); };
  const cancel = async () => { await api.delete(`/team/invite/${inv.invite_id}`); toast.success("Invite cancelled"); onChange(); };
  return (
    <div className="flex items-center justify-between border-b border-slate-100 px-4 py-3 last:border-0" data-testid={`invite-${inv.invite_id}`}>
      <div>
        <p className="text-sm font-medium text-slate-800">{inv.email}</p>
        <p className="text-xs text-slate-400">{ROLE_LABEL[inv.role]} · invited {fmtDate(inv.created_at)}</p>
      </div>
      <div className="flex items-center gap-1.5">
        <button data-testid="copy-invite" onClick={copy} className="rounded-md border border-slate-200 p-1.5 text-slate-500 hover:bg-slate-50">{copied ? <Check className="h-4 w-4 text-emerald-600" /> : <Copy className="h-4 w-4" />}</button>
        {isAdmin && <button data-testid="cancel-invite" onClick={cancel} className="rounded-md border border-slate-200 p-1.5 text-slate-500 hover:bg-rose-50 hover:text-rose-600"><Trash2 className="h-4 w-4" /></button>}
      </div>
    </div>
  );
}

function OrgSettings({ org, isAdmin, onSaved }) {
  const [form, setForm] = useState({ name: org?.name || "", industry: org?.industry || "", review_frequency_days: org?.review_frequency_days || 365 });
  const [busy, setBusy] = useState(false);
  const save = async () => {
    setBusy(true);
    try { await api.patch("/organization", { ...form, review_frequency_days: Number(form.review_frequency_days) }); toast.success("Organization updated"); onSaved(); }
    catch (err) { toast.error(apiError(err)); } finally { setBusy(false); }
  };
  return (
    <Card className="p-5">
      <h3 className="font-display text-base font-semibold text-slate-900">Organization</h3>
      <div className="mt-4 space-y-4">
        <div>
          <Label className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-slate-500">Name</Label>
          <Input data-testid="org-name" value={form.name} disabled={!isAdmin} onChange={(e) => setForm({ ...form, name: e.target.value })} />
        </div>
        <div>
          <Label className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-slate-500">Industry</Label>
          <Select value={form.industry} disabled={!isAdmin} onValueChange={(v) => setForm({ ...form, industry: v })}>
            <SelectTrigger data-testid="org-industry"><SelectValue /></SelectTrigger>
            <SelectContent>{["Financial Services", "Insurance", "Healthcare", "HR Technology", "Professional Services", "Other"].map((i) => <SelectItem key={i} value={i}>{i}</SelectItem>)}</SelectContent>
          </Select>
        </div>
        <div>
          <Label className="mb-1.5 block text-xs font-semibold uppercase tracking-wide text-slate-500">Review cadence</Label>
          <Select value={String(form.review_frequency_days)} disabled={!isAdmin} onValueChange={(v) => setForm({ ...form, review_frequency_days: v })}>
            <SelectTrigger data-testid="org-cadence"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="90">Quarterly (90 days)</SelectItem>
              <SelectItem value="180">Semi-annual (180 days)</SelectItem>
              <SelectItem value="365">Annual (365 days)</SelectItem>
            </SelectContent>
          </Select>
        </div>
        {isAdmin && (
          <button data-testid="org-save" disabled={busy} onClick={save} className="inline-flex w-full items-center justify-center gap-2 rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-60">
            {busy && <Loader2 className="h-4 w-4 animate-spin" />} Save settings
          </button>
        )}
      </div>
    </Card>
  );
}
