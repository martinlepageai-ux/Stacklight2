import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import { useAuth, apiError } from "@/context/AuthContext";
import AuthShell from "@/components/AuthShell";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { toast } from "sonner";
import { Loader2, ArrowLeft } from "lucide-react";

export default function ResetPassword() {
  const { resetPassword } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const token = params.get("token") || "";
  const [form, setForm] = useState({ next: "", confirm: "" });
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const set = (k) => (e) => setForm((f) => ({ ...f, [k]: e.target.value }));

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    if (form.next !== form.confirm) { setError("Passwords do not match."); return; }
    if (form.next.length < 6) { setError("Password must be at least 6 characters."); return; }
    setLoading(true);
    try {
      await resetPassword(token, form.next);
      toast.success("Password reset — please sign in");
      navigate("/login");
    } catch (err) {
      setError(apiError(err));
    } finally {
      setLoading(false);
    }
  };

  if (!token) {
    return (
      <AuthShell>
        <h1 className="font-display text-2xl font-bold tracking-tight text-slate-900">Invalid reset link</h1>
        <p className="mt-2 text-sm text-slate-500">This link is missing its reset token. Please request a new one.</p>
        <Link to="/forgot-password" data-testid="request-new-link" className="mt-6 inline-flex items-center gap-1.5 text-sm font-medium text-blue-600 hover:underline">
          <ArrowLeft className="h-4 w-4" /> Request a new link
        </Link>
      </AuthShell>
    );
  }

  return (
    <AuthShell>
      <h1 className="font-display text-2xl font-bold tracking-tight text-slate-900">Choose a new password</h1>
      <p className="mt-1.5 text-sm text-slate-500">Set a new password for your Stacklight account.</p>
      <form onSubmit={submit} className="mt-7 space-y-4">
        <div>
          <Label htmlFor="next" className="text-xs font-semibold uppercase tracking-wide text-slate-500">New password</Label>
          <Input id="next" data-testid="reset-password-input" type="password" required minLength={6} value={form.next} onChange={set("next")} placeholder="At least 6 characters" className="mt-1.5" />
        </div>
        <div>
          <Label htmlFor="confirm" className="text-xs font-semibold uppercase tracking-wide text-slate-500">Confirm new password</Label>
          <Input id="confirm" data-testid="reset-confirm-input" type="password" required value={form.confirm} onChange={set("confirm")} placeholder="Re-enter new password" className="mt-1.5" />
        </div>
        {error && <p data-testid="reset-error" className="text-sm text-rose-600">{error}</p>}
        <button data-testid="reset-submit-btn" type="submit" disabled={loading}
          className="flex w-full items-center justify-center gap-2 rounded-md bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-blue-700 disabled:opacity-60">
          {loading && <Loader2 className="h-4 w-4 animate-spin" />} Reset password
        </button>
      </form>
      <p className="mt-6 text-center text-sm text-slate-500">
        <Link to="/login" data-testid="reset-back-login" className="font-medium text-blue-600 hover:underline">Back to sign in</Link>
      </p>
    </AuthShell>
  );
}
