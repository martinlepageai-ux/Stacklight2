import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useAuth, apiError } from "@/context/AuthContext";
import AuthShell, { GoogleButton } from "@/components/AuthShell";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { toast } from "sonner";
import { Loader2 } from "lucide-react";

export default function Register() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const inviteToken = params.get("invite") || "";

  const [form, setForm] = useState({ name: "", email: "", password: "", org_name: "" });
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const payload = { ...form };
      if (inviteToken) payload.invite_token = inviteToken;
      await register(payload);
      toast.success("Welcome to Stacklight");
      navigate("/dashboard");
    } catch (err) {
      setError(apiError(err));
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthShell>
      <h1 className="font-display text-2xl font-bold tracking-tight text-slate-900">
        {inviteToken ? "Join your team" : "Create your organization"}
      </h1>
      <p className="mt-1.5 text-sm text-slate-500">
        {inviteToken ? "Complete your account to accept the invite." : "Set up your AI governance registry in minutes."}
      </p>

      <div className="mt-7"><GoogleButton label="Sign up with Google" /></div>
      <div className="my-5 flex items-center gap-3 text-xs uppercase tracking-wider text-slate-400">
        <span className="h-px flex-1 bg-slate-200" /> or <span className="h-px flex-1 bg-slate-200" />
      </div>

      <form onSubmit={submit} className="space-y-4">
        <div>
          <Label htmlFor="name" className="text-xs font-semibold uppercase tracking-wide text-slate-500">Full name</Label>
          <Input id="name" data-testid="register-name-input" required value={form.name} onChange={set("name")} placeholder="Jordan Pierce" className="mt-1.5" />
        </div>
        {!inviteToken && (
          <div>
            <Label htmlFor="org" className="text-xs font-semibold uppercase tracking-wide text-slate-500">Organization name</Label>
            <Input id="org" data-testid="register-org-input" required value={form.org_name} onChange={set("org_name")} placeholder="Meridian Regional Bank" className="mt-1.5" />
          </div>
        )}
        <div>
          <Label htmlFor="email" className="text-xs font-semibold uppercase tracking-wide text-slate-500">Work email</Label>
          <Input id="email" data-testid="register-email-input" type="email" required value={form.email} onChange={set("email")} placeholder="you@company.com" className="mt-1.5" />
        </div>
        <div>
          <Label htmlFor="password" className="text-xs font-semibold uppercase tracking-wide text-slate-500">Password</Label>
          <Input id="password" data-testid="register-password-input" type="password" required minLength={6} value={form.password} onChange={set("password")} placeholder="At least 6 characters" className="mt-1.5" />
        </div>
        {error && <p data-testid="register-error" className="text-sm text-rose-600">{error}</p>}
        <button data-testid="register-submit-btn" type="submit" disabled={loading}
          className="flex w-full items-center justify-center gap-2 rounded-md bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-blue-700 disabled:opacity-60">
          {loading && <Loader2 className="h-4 w-4 animate-spin" />} {inviteToken ? "Join team" : "Create organization"}
        </button>
      </form>

      <p className="mt-6 text-center text-sm text-slate-500">
        Already have an account?{" "}
        <Link to="/login" data-testid="goto-login" className="font-medium text-blue-600 hover:underline">Sign in</Link>
      </p>
    </AuthShell>
  );
}
