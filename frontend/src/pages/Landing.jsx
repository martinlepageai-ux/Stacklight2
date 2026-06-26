import { Link } from "react-router-dom";
import {
  ShieldCheck, FileSearch, GitBranch, Gauge, Building2, ArrowRight,
  AlertTriangle, CheckCircle2, ScrollText,
} from "lucide-react";

const FEATURES = [
  { icon: FileSearch, title: "AI Use Registry", desc: "Structured intake that auto-scores every tool across five risk dimensions into a Low/Medium/High/Prohibited tier — your authoritative AI inventory, not a spreadsheet." },
  { icon: GitBranch, title: "Risk-Tiered Approval", desc: "Low auto-approves, Medium routes to compliance, High triggers Legal & Security sign-off. Every decision timestamped with conditions and accountability." },
  { icon: ScrollText, title: "Continuous Evidence", desc: "Periodic reviews, incident logging, and an exportable evidence chain per tool. The package you hand an auditor — generated while your team works." },
  { icon: Gauge, title: "Regulatory Posture", desc: "Live EU AI Act, NIST AI RMF, HIPAA, NYC LL144 and financial-services status for your entire AI portfolio. A real answer, not an estimate." },
  { icon: Building2, title: "Vendor Risk Scorecard", desc: "A 12-question structured assessment generating a scored vendor profile — documented third-party due diligence regulators now expect." },
  { icon: ShieldCheck, title: "Audit-Ready in Hours", desc: "Go from policy document and spreadsheet to system of record, risk assessments, and audit-ready exports the same day you set up." },
];

export default function Landing() {
  return (
    <div className="min-h-screen bg-white">
      {/* Nav */}
      <header className="sticky top-0 z-30 border-b border-slate-200 bg-white/80 backdrop-blur-md">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-6 py-4">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded-md bg-blue-600">
              <ShieldCheck className="h-5 w-5 text-white" strokeWidth={2} />
            </div>
            <span className="font-display text-lg font-bold tracking-tight text-slate-900">Stacklight</span>
          </div>
          <div className="flex items-center gap-3">
            <Link to="/login" data-testid="nav-login" className="text-sm font-medium text-slate-600 hover:text-slate-900">Sign in</Link>
            <Link to="/register" data-testid="nav-register" className="rounded-md bg-blue-600 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-blue-700">Start free</Link>
          </div>
        </div>
      </header>

      {/* Hero */}
      <section className="relative overflow-hidden bg-slate-950">
        <div className="absolute inset-0 opacity-[0.07]" style={{ backgroundImage: "radial-gradient(circle at 1px 1px, #fff 1px, transparent 0)", backgroundSize: "32px 32px" }} />
        <div className="relative mx-auto max-w-7xl px-6 py-24 sm:py-28">
          <div className="max-w-3xl">
            <div className="inline-flex items-center gap-2 rounded-full border border-slate-700 bg-slate-900 px-3 py-1 text-xs font-medium text-slate-300">
              <span className="h-1.5 w-1.5 rounded-full bg-blue-400" /> AI Use Registry & Continuous Compliance Evidence
            </div>
            <h1 className="mt-6 font-display text-4xl font-bold leading-[1.05] tracking-tight text-white sm:text-6xl">
              The operational layer between your AI policy and AI practice.
            </h1>
            <p className="mt-6 max-w-2xl text-lg leading-relaxed text-slate-300">
              Every company has an AI policy. Almost none can prove it's being followed. Stacklight is the system of record
              that registers, risk-scores, and approves every AI tool — generating continuous, audit-ready evidence.
            </p>
            <div className="mt-9 flex flex-wrap items-center gap-3">
              <Link to="/register" data-testid="hero-cta-register" className="inline-flex items-center gap-2 rounded-md bg-blue-600 px-5 py-3 text-sm font-semibold text-white transition-colors hover:bg-blue-700">
                Build your AI registry <ArrowRight className="h-4 w-4" />
              </Link>
              <Link to="/login" data-testid="hero-cta-login" className="inline-flex items-center gap-2 rounded-md border border-slate-700 px-5 py-3 text-sm font-semibold text-slate-200 transition-colors hover:bg-slate-900">
                Sign in
              </Link>
            </div>
          </div>
        </div>
      </section>

      {/* Audit scenario */}
      <section className="border-b border-slate-200 bg-slate-50">
        <div className="mx-auto grid max-w-7xl gap-6 px-6 py-16 md:grid-cols-2">
          <div className="rounded-md border border-rose-200 bg-white p-7">
            <div className="flex items-center gap-2 text-rose-600">
              <AlertTriangle className="h-5 w-5" strokeWidth={1.75} />
              <span className="text-xs font-semibold uppercase tracking-[0.15em]">Without Stacklight</span>
            </div>
            <h3 className="mt-4 font-display text-xl font-semibold text-slate-900">"Show me your AI governance."</h3>
            <p className="mt-3 text-sm leading-relaxed text-slate-600">
              A pause. Then a 40-page policy document. Then a six-week consulting scramble to reconstruct which tools
              are running, who approved them, and what data they touch. Remediation routinely costs $1–5M.
            </p>
          </div>
          <div className="rounded-md border border-emerald-200 bg-white p-7">
            <div className="flex items-center gap-2 text-emerald-600">
              <CheckCircle2 className="h-5 w-5" strokeWidth={1.75} />
              <span className="text-xs font-semibold uppercase tracking-[0.15em]">With Stacklight</span>
            </div>
            <h3 className="mt-4 font-display text-xl font-semibold text-slate-900">One export. Same day.</h3>
            <p className="mt-3 text-sm leading-relaxed text-slate-600">
              Registered AI tools, risk assessments, approval chains, conditions, periodic reviews, and incidents —
              a structured, timestamped evidence package. The CCO answers in hours, not weeks.
            </p>
          </div>
        </div>
      </section>

      {/* Features */}
      <section className="mx-auto max-w-7xl px-6 py-20">
        <p className="text-xs font-semibold uppercase tracking-[0.15em] text-blue-600">The platform</p>
        <h2 className="mt-3 max-w-2xl font-display text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl">
          Governance that generates proof, continuously.
        </h2>
        <div className="mt-12 grid gap-px overflow-hidden rounded-md border border-slate-200 bg-slate-200 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map((f) => {
            const Icon = f.icon;
            return (
              <div key={f.title} className="group bg-white p-7 transition-colors hover:bg-slate-50">
                <div className="flex h-10 w-10 items-center justify-center rounded-md border border-slate-200 bg-slate-50 text-blue-600 transition-colors group-hover:border-blue-200 group-hover:bg-blue-50">
                  <Icon className="h-5 w-5" strokeWidth={1.75} />
                </div>
                <h3 className="mt-5 font-display text-lg font-semibold text-slate-900">{f.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-slate-600">{f.desc}</p>
              </div>
            );
          })}
        </div>
      </section>

      {/* CTA */}
      <section className="bg-slate-950">
        <div className="mx-auto max-w-7xl px-6 py-16 text-center">
          <h2 className="font-display text-3xl font-bold tracking-tight text-white sm:text-4xl">Make governance real.</h2>
          <p className="mx-auto mt-4 max-w-xl text-slate-300">Setup takes hours, not months. Your first audit export is ready the same day.</p>
          <Link to="/register" data-testid="cta-bottom-register" className="mt-8 inline-flex items-center gap-2 rounded-md bg-blue-600 px-6 py-3 text-sm font-semibold text-white transition-colors hover:bg-blue-700">
            Get started <ArrowRight className="h-4 w-4" />
          </Link>
        </div>
      </section>

      <footer className="border-t border-slate-200 bg-white">
        <div className="mx-auto flex max-w-7xl items-center justify-between px-6 py-6 text-sm text-slate-500">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-blue-600" />
            <span className="font-display font-semibold text-slate-700">Stacklight</span>
          </div>
          <p>© 2026 Stacklight · AI Governance Evidence Platform</p>
        </div>
      </footer>
    </div>
  );
}
