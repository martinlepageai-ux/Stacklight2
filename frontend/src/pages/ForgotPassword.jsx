import { useState } from "react";
import { Link } from "react-router-dom";
import { useAuth, apiError } from "@/context/AuthContext";
import AuthShell from "@/components/AuthShell";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Loader2, MailCheck, ArrowLeft } from "lucide-react";

export default function ForgotPassword() {
  const { forgotPassword } = useAuth();
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      await forgotPassword(email);
      setSent(true);
    } catch (err) {
      setError(apiError(err));
    } finally {
      setLoading(false);
    }
  };

  return (
    <AuthShell>
      {sent ? (
        <div data-testid="forgot-success" className="text-center">
          <div className="mx-auto mb-4 flex h-12 w-12 items-center justify-center rounded-full border border-emerald-200 bg-emerald-50 text-emerald-600">
            <MailCheck className="h-6 w-6" strokeWidth={1.5} />
          </div>
          <h1 className="font-display text-2xl font-bold tracking-tight text-slate-900">Check your inbox</h1>
          <p className="mt-2 text-sm text-slate-500">
            If an account exists for <span className="font-medium text-slate-700">{email}</span>, we've sent a password reset link. It expires in 1 hour.
          </p>
          <Link to="/login" data-testid="back-to-login" className="mt-6 inline-flex items-center gap-1.5 text-sm font-medium text-blue-600 hover:underline">
            <ArrowLeft className="h-4 w-4" /> Back to sign in
          </Link>
        </div>
      ) : (
        <>
          <h1 className="font-display text-2xl font-bold tracking-tight text-slate-900">Reset your password</h1>
          <p className="mt-1.5 text-sm text-slate-500">Enter your work email and we'll send you a reset link.</p>
          <form onSubmit={submit} className="mt-7 space-y-4">
            <div>
              <Label htmlFor="email" className="text-xs font-semibold uppercase tracking-wide text-slate-500">Work email</Label>
              <Input id="email" data-testid="forgot-email-input" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="you@company.com" className="mt-1.5" />
            </div>
            {error && <p data-testid="forgot-error" className="text-sm text-rose-600">{error}</p>}
            <button data-testid="forgot-submit-btn" type="submit" disabled={loading}
              className="flex w-full items-center justify-center gap-2 rounded-md bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white transition-colors hover:bg-blue-700 disabled:opacity-60">
              {loading && <Loader2 className="h-4 w-4 animate-spin" />} Send reset link
            </button>
          </form>
          <p className="mt-6 text-center text-sm text-slate-500">
            Remembered it?{" "}
            <Link to="/login" data-testid="forgot-back-login" className="font-medium text-blue-600 hover:underline">Sign in</Link>
          </p>
        </>
      )}
    </AuthShell>
  );
}
