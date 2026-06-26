import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { useAuth, apiError } from "@/context/AuthContext";
import AuthShell from "@/components/AuthShell";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { toast } from "sonner";
import { Loader2, ShieldCheck } from "lucide-react";

export default function Setup() {
  const { setup } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ name: "", org_name: "", email: "", password: "" });
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      await setup(form);
      toast.success("Setup complete — welcome to Stacklight");
      navigate("/dashboard");
    } catch (err) {
      setError(apiError(err));
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthShell>
      <div className="mb-2 inline-flex items-center gap-2 rounded-full border border-blue-200 bg-blue-50 px-3 py-1 text-xs font-medium text-blue-700">
        <ShieldCheck className="h-3.5 w-3.5" /> First-run setup
      </div>
      <h1 className="font-display text-2xl font-bold tracking-tight text-slate-900">Create your admin account</h1>
      <p className="mt-1.5 text-sm text-slate-500">This is the one-time setup for your Stacklight workspace. You'll become the organization administrator.</p>

      <form onSubmit={submit} className="mt-7 space-y-4">
        <div>
          <Label htmlFor="name" className="text-xs font-semibold uppercase tracking-wide text-slate-500">Full name</Label>
          <Input id="name" data-testid="setup-name-input" required value={form.name} onChange={set("name")} placeholder="Jordan Pierce" className="mt-1.5" />
        </div>
        <div>
          <Label htmlFor="org" className="text-xs font-semibold uppercase tracking-wide text-slate-500">Organization name</Label>
          <Input id="org" data-testid="setup-org-input" required value={form.org_name} onChange={set("org_name")} placeholder="Meridian Regional Bank" className="mt-1.5" />
        </div>
        <div>
          <Label htmlFor="email" className="text-xs font-semibold uppercase tracking-wide text-slate-500">Work email</Label>
          <Input id="email" data-testid="setup-email-input" type="email" required value={form.email} onChange={set("email")} placeholder="you@company.com" className="mt-1.5" />
        </div>
        <div>
          <Label htmlFor="password" className="text-xs font-semibold uppercase tracking-wide text-slate-500">Password</Label>
          <Input id="password" data-testid="setup-password-input" type="password" required minLength={6} value={form.password} onChange={set("password")} placeholder="At least 6 characters" className="mt-1.5" />
        </div>
        {error && <p data-testid="setup-error" className="text-sm text-rose-600">{error}</p>}
        <button data-testid="setup-submit-btn" type="submit" disabled={loading}
          className="flex w-full items-center justify-center gap-2 rounded-md bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-blue-700 disabled:opacity-60">
          {loading && <Loader2 className="h-4 w-4 animate-spin" />} Complete setup
        </button>
      </form>
    </AuthShell>
  );
}
