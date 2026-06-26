import {
  LayoutDashboard, Database, ClipboardCheck, ShieldCheck,
  Building2, AlertTriangle, CalendarClock, Users,
} from "lucide-react";

export const RISK_TIER = {
  Low: { label: "Low", badge: "bg-emerald-50 text-emerald-700 border-emerald-200", dot: "bg-emerald-500", solid: "bg-emerald-600", text: "text-emerald-700", chart: "#059669" },
  Medium: { label: "Medium", badge: "bg-amber-50 text-amber-700 border-amber-200", dot: "bg-amber-500", solid: "bg-amber-500", text: "text-amber-700", chart: "#d97706" },
  High: { label: "High", badge: "bg-rose-50 text-rose-700 border-rose-200", dot: "bg-rose-500", solid: "bg-rose-600", text: "text-rose-700", chart: "#e11d48" },
  Prohibited: { label: "Prohibited", badge: "bg-slate-200 text-slate-800 border-slate-300", dot: "bg-slate-800", solid: "bg-slate-800", text: "text-slate-800", chart: "#1e293b" },
};

export const STATUS_META = {
  approved: { label: "Approved", badge: "bg-emerald-50 text-emerald-700 border-emerald-200" },
  pending_review: { label: "Pending Review", badge: "bg-blue-50 text-blue-700 border-blue-200" },
  changes_requested: { label: "Changes Requested", badge: "bg-amber-50 text-amber-700 border-amber-200" },
  declined: { label: "Declined", badge: "bg-rose-50 text-rose-700 border-rose-200" },
  suspended: { label: "Suspended", badge: "bg-slate-100 text-slate-700 border-slate-300" },
  scheduled: { label: "Scheduled", badge: "bg-slate-100 text-slate-700 border-slate-200" },
  overdue: { label: "Overdue", badge: "bg-rose-50 text-rose-700 border-rose-200" },
  completed: { label: "Completed", badge: "bg-emerald-50 text-emerald-700 border-emerald-200" },
  open: { label: "Open", badge: "bg-rose-50 text-rose-700 border-rose-200" },
  investigating: { label: "Investigating", badge: "bg-amber-50 text-amber-700 border-amber-200" },
  resolved: { label: "Resolved", badge: "bg-emerald-50 text-emerald-700 border-emerald-200" },
};

export const ROLE_LABEL = {
  admin: "Administrator",
  compliance_manager: "Compliance Manager",
  reviewer: "Reviewer (Legal/Security)",
  business_user: "Business User",
};

export const NAV = [
  { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  { to: "/registry", label: "AI Registry", icon: Database },
  { to: "/approvals", label: "Approvals", icon: ClipboardCheck, badgeKey: "pending" },
  { to: "/regulatory", label: "Regulatory Posture", icon: ShieldCheck },
  { to: "/vendors", label: "Vendor Risk", icon: Building2 },
  { to: "/incidents", label: "Incidents", icon: AlertTriangle },
  { to: "/reviews", label: "Periodic Reviews", icon: CalendarClock },
  { to: "/team", label: "Team & Settings", icon: Users },
];

export function fmtDate(iso) {
  if (!iso) return "—";
  try { return new Date(iso).toLocaleDateString("en-US", { year: "numeric", month: "short", day: "numeric" }); }
  catch { return "—"; }
}

export function fmtDateTime(iso) {
  if (!iso) return "—";
  try { return new Date(iso).toLocaleString("en-US", { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" }); }
  catch { return "—"; }
}
