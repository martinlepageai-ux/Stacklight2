import { useState, useEffect, useCallback } from "react";
import { NavLink, useNavigate, Link } from "react-router-dom";
import { useAuth } from "@/context/AuthContext";
import { NAV, ROLE_LABEL, fmtDateTime } from "@/lib/meta";
import api from "@/lib/api";
import { Bell, Plus, LogOut, ShieldCheck, Check, ChevronDown } from "lucide-react";
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuTrigger, DropdownMenuSeparator, DropdownMenuLabel,
} from "@/components/ui/dropdown-menu";

export default function Layout({ children }) {
  const { user, organization, logout } = useAuth();
  const navigate = useNavigate();
  const [counts, setCounts] = useState({ pending: 0 });
  const [notifs, setNotifs] = useState({ items: [], unread: 0 });

  const loadCounts = useCallback(async () => {
    try {
      const [d, n] = await Promise.all([api.get("/dashboard"), api.get("/notifications")]);
      setCounts({ pending: d.data.pending });
      setNotifs(n.data);
    } catch {}
  }, []);

  useEffect(() => {
    loadCounts();
    const id = setInterval(loadCounts, 30000);
    return () => clearInterval(id);
  }, [loadCounts]);

  const markAll = async () => {
    await api.post("/notifications/read-all");
    loadCounts();
  };

  const handleLogout = async () => {
    await logout();
    navigate("/login");
  };

  const initials = (user?.name || "U").split(" ").map((s) => s[0]).slice(0, 2).join("").toUpperCase();

  return (
    <div className="flex min-h-screen bg-slate-50">
      {/* Sidebar */}
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-64 flex-col border-r border-slate-800 bg-slate-950 lg:flex">
        <Link to="/dashboard" className="flex items-center gap-2.5 px-6 py-5 border-b border-slate-800/80">
          <div className="flex h-8 w-8 items-center justify-center rounded-md bg-blue-600">
            <ShieldCheck className="h-5 w-5 text-white" strokeWidth={2} />
          </div>
          <span className="font-display text-lg font-bold tracking-tight text-white">Stacklight</span>
        </Link>

        <div className="px-4 pt-5">
          <button
            data-testid="sidebar-register-btn"
            onClick={() => navigate("/intake")}
            className="flex w-full items-center justify-center gap-2 rounded-md bg-blue-600 px-3 py-2.5 text-sm font-medium text-white transition-colors duration-150 hover:bg-blue-700"
          >
            <Plus className="h-4 w-4" strokeWidth={2} /> Register AI Tool
          </button>
        </div>

        <nav className="mt-5 flex-1 space-y-1 px-3">
          {NAV.map((item) => {
            const Icon = item.icon;
            const badge = item.badgeKey ? counts[item.badgeKey] : 0;
            return (
              <NavLink
                key={item.to}
                to={item.to}
                data-testid={`nav-${item.label.toLowerCase().replace(/[^a-z]+/g, "-")}`}
                className={({ isActive }) =>
                  `group flex items-center justify-between rounded-md px-3 py-2 text-sm font-medium transition-colors duration-150 ${
                    isActive ? "bg-slate-800 text-white" : "text-slate-400 hover:bg-slate-900 hover:text-slate-200"
                  }`
                }
              >
                <span className="flex items-center gap-3">
                  <Icon className="h-[18px] w-[18px]" strokeWidth={1.75} />
                  {item.label}
                </span>
                {item.pro ? (
                  <span className="rounded bg-gradient-to-r from-blue-500 to-violet-500 px-1.5 py-0.5 text-[9px] font-bold uppercase tracking-wide text-white">Pro</span>
                ) : badge > 0 ? (
                  <span className="rounded-full bg-blue-600 px-2 py-0.5 text-[10px] font-semibold text-white">{badge}</span>
                ) : null}
              </NavLink>
            );
          })}
        </nav>

        <div className="border-t border-slate-800/80 p-4">
          <p className="text-[10px] uppercase tracking-[0.15em] text-slate-500">Organization</p>
          <p className="mt-1 truncate text-sm font-medium text-slate-200">{organization?.name || "—"}</p>
        </div>
      </aside>

      {/* Main */}
      <div className="flex flex-1 flex-col lg:pl-64">
        <header className="sticky top-0 z-20 flex h-16 items-center justify-between border-b border-slate-200 bg-white/80 px-5 backdrop-blur-md sm:px-8">
          <div className="flex items-center gap-2 lg:hidden">
            <ShieldCheck className="h-6 w-6 text-blue-600" />
            <span className="font-display font-bold">Stacklight</span>
          </div>
          <div className="hidden lg:block">
            <p className="text-xs uppercase tracking-[0.15em] text-slate-400">AI Use Registry & Compliance Evidence</p>
          </div>

          <div className="flex items-center gap-2">
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <button data-testid="notifications-btn" className="relative rounded-md p-2 text-slate-500 transition-colors hover:bg-slate-100">
                  <Bell className="h-5 w-5" strokeWidth={1.75} />
                  {notifs.unread > 0 && (
                    <span className="absolute right-1 top-1 h-2 w-2 rounded-full bg-rose-500 ring-2 ring-white" />
                  )}
                </button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="w-80">
                <div className="flex items-center justify-between px-2 py-1.5">
                  <DropdownMenuLabel className="p-0">Notifications</DropdownMenuLabel>
                  {notifs.unread > 0 && (
                    <button data-testid="mark-all-read-btn" onClick={markAll} className="text-xs font-medium text-blue-600 hover:underline">Mark all read</button>
                  )}
                </div>
                <DropdownMenuSeparator />
                <div className="max-h-80 overflow-y-auto">
                  {notifs.items.length === 0 && <p className="px-3 py-6 text-center text-sm text-slate-400">No notifications</p>}
                  {notifs.items.map((n) => (
                    <Link
                      key={n.notification_id}
                      to={n.link || "#"}
                      data-testid="notification-item"
                      className={`block border-b border-slate-100 px-3 py-2.5 text-sm hover:bg-slate-50 ${!n.read ? "bg-blue-50/40" : ""}`}
                    >
                      <p className="font-medium text-slate-800">{n.title}</p>
                      <p className="text-xs text-slate-500">{n.message}</p>
                      <p className="mt-0.5 text-[10px] text-slate-400">{fmtDateTime(n.created_at)}</p>
                    </Link>
                  ))}
                </div>
              </DropdownMenuContent>
            </DropdownMenu>

            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <button data-testid="user-menu-btn" className="flex items-center gap-2 rounded-md py-1.5 pl-1.5 pr-2 transition-colors hover:bg-slate-100">
                  {user?.picture ? (
                    <img src={user.picture} alt="" className="h-8 w-8 rounded-full object-cover" />
                  ) : (
                    <span className="flex h-8 w-8 items-center justify-center rounded-full bg-slate-900 text-xs font-semibold text-white">{initials}</span>
                  )}
                  <span className="hidden text-left sm:block">
                    <span className="block text-sm font-medium leading-tight text-slate-800">{user?.name}</span>
                    <span className="block text-[11px] leading-tight text-slate-400">{ROLE_LABEL[user?.role] || user?.role}</span>
                  </span>
                  <ChevronDown className="h-4 w-4 text-slate-400" />
                </button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="w-56">
                <DropdownMenuLabel>
                  <p className="text-sm font-medium">{user?.name}</p>
                  <p className="text-xs font-normal text-slate-500">{user?.email}</p>
                </DropdownMenuLabel>
                <DropdownMenuSeparator />
                <DropdownMenuItem onClick={() => navigate("/team")} data-testid="menu-team">
                  <Check className="mr-2 h-4 w-4 opacity-0" /> Team & Settings
                </DropdownMenuItem>
                <DropdownMenuItem onClick={handleLogout} data-testid="logout-btn" className="text-rose-600 focus:text-rose-600">
                  <LogOut className="mr-2 h-4 w-4" /> Sign out
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </div>
        </header>

        <main className="flex-1 px-5 py-7 sm:px-8">{children}</main>
      </div>
    </div>
  );
}
