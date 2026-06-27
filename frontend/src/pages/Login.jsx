import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth, apiError } from "@/context/AuthContext";
import AuthShell, { GoogleButton } from "@/components/AuthShell";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { toast } from "sonner";
import { Loader2 } from "lucide-react";

export default function Login() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      await login(email, password);
      toast.success("Signed in");
      navigate("/dashboard");
    } catch (err) {
      setError(apiError(err));
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthShell>
      <h1 className="font-display text-2xl font-bold tracking-tight text-slate-900">Sign in to Stacklight</h1>
      <p className="mt-1.5 text-sm text-slate-500">Access your AI governance registry.</p>

      <div className="mt-7">
        <GoogleButton />
      </div>
      <div className="my-5 flex items-center gap-3 text-xs uppercase tracking-wider text-slate-400">
        <span className="h-px flex-1 bg-slate-200" /> or <span className="h-px flex-1 bg-slate-200" />
      </div>

      <form onSubmit={submit} className="space-y-4">
        <div>
          <Label htmlFor="email" className="text-xs font-semibold uppercase tracking-wide text-slate-500">Work email</Label>
          <Input id="email" data-testid="login-email-input" type="email" required value={email}
            onChange={(e) => setEmail(e.target.value)} placeholder="you@company.com" className="mt-1.5" />
        </div>
        <div>
          <div className="flex items-center justify-between">
            <Label htmlFor="password" className="text-xs font-semibold uppercase tracking-wide text-slate-500">Password</Label>
            <Link to="/forgot-password" data-testid="forgot-password-link" className="text-xs font-medium text-blue-600 hover:underline">Forgot password?</Link>
          </div>
          <Input id="password" data-testid="login-password-input" type="password" required value={password}
            onChange={(e) => setPassword(e.target.value)} placeholder="••••••••" className="mt-1.5" />
        </div>
        {error && <p data-testid="login-error" className="text-sm text-rose-600">{error}</p>}
        <button data-testid="login-submit-btn" type="submit" disabled={loading}
          className="flex w-full items-center justify-center gap-2 rounded-md bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-blue-700 disabled:opacity-60">
          {loading && <Loader2 className="h-4 w-4 animate-spin" />} Sign in
        </button>
      </form>

      <p className="mt-6 text-center text-sm text-slate-500">
        New to Stacklight?{" "}
        <Link to="/register" data-testid="goto-register" className="font-medium text-blue-600 hover:underline">Create an organization</Link>
      </p>
    </AuthShell>
  );
}
