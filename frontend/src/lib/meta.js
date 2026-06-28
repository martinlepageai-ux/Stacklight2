import {
  LayoutDashboard, Database, ClipboardCheck, ShieldCheck,
  Building2, AlertTriangle, CalendarClock, Users, Network,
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
  { to: "/blackboard", label: "Prooflight", icon: Network, pro: true },
  { to: "/team", label: "Team & Settings", icon: Users },
];

// Prooflight — canonical claim-confidence classes (IF-3857 event-envelope + proof-packet v1)
export const BB_CONFIDENCE = {
  "verified": { label: "Verified", badge: "bg-emerald-50 text-emerald-700 border-emerald-200", dot: "bg-emerald-500" },
  "claimed": { label: "Claimed", badge: "bg-blue-50 text-blue-700 border-blue-200", dot: "bg-blue-500" },
  "inferred": { label: "Inferred", badge: "bg-amber-50 text-amber-700 border-amber-200", dot: "bg-amber-500" },
  "stale": { label: "Stale", badge: "bg-orange-50 text-orange-700 border-orange-200", dot: "bg-orange-500" },
  "missing": { label: "Missing", badge: "bg-slate-100 text-slate-600 border-slate-200", dot: "bg-slate-400" },
  "blocked": { label: "Blocked", badge: "bg-rose-50 text-rose-700 border-rose-200", dot: "bg-rose-500" },
  "not_claimed": { label: "Not claimed", badge: "bg-slate-100 text-slate-500 border-slate-200", dot: "bg-slate-300" },
};

export const BB_CLAIM = [
  { key: "verified", label: "Verified now", accent: "text-emerald-700", ring: "border-emerald-200 bg-emerald-50/50" },
  { key: "design_partner", label: "Design-partner only", accent: "text-blue-700", ring: "border-blue-200 bg-blue-50/50" },
  { key: "roadmap", label: "Roadmap", accent: "text-violet-700", ring: "border-violet-200 bg-violet-50/50" },
  { key: "not_claimed", label: "Not claimed", accent: "text-slate-600", ring: "border-slate-200 bg-slate-50" },
];

// if.blackboard task statuses & priorities
export const BB_STATUS = {
  open: { label: "Open", badge: "bg-slate-100 text-slate-700 border-slate-200", dot: "bg-slate-400" },
  in_progress: { label: "In Progress", badge: "bg-blue-50 text-blue-700 border-blue-200", dot: "bg-blue-500" },
  blocked: { label: "Blocked", badge: "bg-rose-50 text-rose-700 border-rose-200", dot: "bg-rose-500" },
  in_review: { label: "In Review", badge: "bg-violet-50 text-violet-700 border-violet-200", dot: "bg-violet-500" },
  done: { label: "Done", badge: "bg-emerald-50 text-emerald-700 border-emerald-200", dot: "bg-emerald-500" },
  cancelled: { label: "Cancelled", badge: "bg-slate-100 text-slate-500 border-slate-200", dot: "bg-slate-300" },
};

export const BB_PRIORITY = {
  low: { label: "Low", badge: "bg-slate-100 text-slate-600 border-slate-200" },
  medium: { label: "Medium", badge: "bg-sky-50 text-sky-700 border-sky-200" },
  high: { label: "High", badge: "bg-amber-50 text-amber-700 border-amber-200" },
  critical: { label: "Critical", badge: "bg-rose-50 text-rose-700 border-rose-200" },
};

export const BB_OUTCOME = {
  success: { label: "Success", badge: "bg-emerald-50 text-emerald-700 border-emerald-200" },
  partial: { label: "Partial", badge: "bg-amber-50 text-amber-700 border-amber-200" },
  blocked: { label: "Blocked", badge: "bg-rose-50 text-rose-700 border-rose-200" },
  abandoned: { label: "Abandoned", badge: "bg-slate-100 text-slate-600 border-slate-200" },
};

export const BB_CHECKPOINT = {
  progress: { label: "Progress", color: "text-blue-600", ring: "ring-blue-200 bg-blue-50" },
  last_verified: { label: "Last Verified", color: "text-emerald-600", ring: "ring-emerald-200 bg-emerald-50" },
  next_step: { label: "Next Step", color: "text-sky-600", ring: "ring-sky-200 bg-sky-50" },
  trap: { label: "Trap", color: "text-rose-600", ring: "ring-rose-200 bg-rose-50" },
  open_question: { label: "Open Question", color: "text-violet-600", ring: "ring-violet-200 bg-violet-50" },
  artifact_ref: { label: "Artifact", color: "text-slate-600", ring: "ring-slate-200 bg-slate-50" },
};

export const BB_SIGNAL = {
  blocker: { label: "Blocker", badge: "bg-rose-50 text-rose-700 border-rose-200" },
  help: { label: "Help", badge: "bg-amber-50 text-amber-700 border-amber-200" },
  escalation: { label: "Escalation", badge: "bg-rose-100 text-rose-800 border-rose-300" },
  verification: { label: "Verification", badge: "bg-emerald-50 text-emerald-700 border-emerald-200" },
  note: { label: "Note", badge: "bg-slate-100 text-slate-600 border-slate-200" },
};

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
