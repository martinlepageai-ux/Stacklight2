import { RISK_TIER, STATUS_META } from "@/lib/meta";

export function RiskBadge({ tier, className = "" }) {
  const meta = RISK_TIER[tier] || RISK_TIER.Low;
  return (
    <span
      data-testid={`risk-badge-${tier}`}
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium ${meta.badge} ${className}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${meta.dot}`} />
      {meta.label}
    </span>
  );
}

export function StatusBadge({ status, className = "" }) {
  const meta = STATUS_META[status] || { label: status, badge: "bg-slate-100 text-slate-700 border-slate-200" };
  return (
    <span
      data-testid={`status-badge-${status}`}
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-medium ${meta.badge} ${className}`}
    >
      {meta.label}
    </span>
  );
}
