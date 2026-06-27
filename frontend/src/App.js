import "@/App.css";
import { BrowserRouter, Routes, Route, Navigate, useLocation } from "react-router-dom";
import { AuthProvider, useAuth } from "@/context/AuthContext";
import { Toaster } from "@/components/ui/sonner";
import Layout from "@/components/Layout";

import Landing from "@/pages/Landing";
import Login from "@/pages/Login";
import Register from "@/pages/Register";
import Setup from "@/pages/Setup";
import ForgotPassword from "@/pages/ForgotPassword";
import ResetPassword from "@/pages/ResetPassword";
import AuthCallback from "@/pages/AuthCallback";
import Dashboard from "@/pages/Dashboard";
import Registry from "@/pages/Registry";
import IntakeForm from "@/pages/IntakeForm";
import ToolDetail from "@/pages/ToolDetail";
import Approvals from "@/pages/Approvals";
import RegulatoryPosture from "@/pages/RegulatoryPosture";
import Vendors from "@/pages/Vendors";
import Incidents from "@/pages/Incidents";
import Reviews from "@/pages/Reviews";
import Team from "@/pages/Team";
import Blackboard from "@/pages/Blackboard";
import BlackboardTask from "@/pages/BlackboardTask";

function FullLoader() {
  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-950">
      <div className="h-8 w-8 animate-spin rounded-full border-2 border-slate-700 border-t-blue-500" />
    </div>
  );
}

function Protected({ children }) {
  const { user, loading } = useAuth();
  if (loading) return <FullLoader />;
  if (!user) return <Navigate to="/login" replace />;
  return <Layout>{children}</Layout>;
}

function PublicOnly({ children }) {
  const { user, loading, setupRequired } = useAuth();
  if (loading) return <FullLoader />;
  if (user) return <Navigate to="/dashboard" replace />;
  if (setupRequired) return <Navigate to="/setup" replace />;
  return children;
}

function SetupGate() {
  const { user, loading, setupRequired } = useAuth();
  if (loading) return <FullLoader />;
  if (user) return <Navigate to="/dashboard" replace />;
  if (setupRequired !== true) return <Navigate to="/login" replace />;
  return <Setup />;
}

function AppRoutes() {
  const location = useLocation();
  if (location.hash?.includes("session_id=")) return <AuthCallback />;

  return (
    <Routes>
      <Route path="/" element={<Landing />} />
      <Route path="/login" element={<PublicOnly><Login /></PublicOnly>} />
      <Route path="/register" element={<PublicOnly><Register /></PublicOnly>} />
      <Route path="/setup" element={<SetupGate />} />
      <Route path="/forgot-password" element={<ForgotPassword />} />
      <Route path="/reset-password" element={<ResetPassword />} />
      <Route path="/dashboard" element={<Protected><Dashboard /></Protected>} />
      <Route path="/registry" element={<Protected><Registry /></Protected>} />
      <Route path="/intake" element={<Protected><IntakeForm /></Protected>} />
      <Route path="/tools/:id" element={<Protected><ToolDetail /></Protected>} />
      <Route path="/approvals" element={<Protected><Approvals /></Protected>} />
      <Route path="/regulatory" element={<Protected><RegulatoryPosture /></Protected>} />
      <Route path="/vendors" element={<Protected><Vendors /></Protected>} />
      <Route path="/incidents" element={<Protected><Incidents /></Protected>} />
      <Route path="/reviews" element={<Protected><Reviews /></Protected>} />
      <Route path="/blackboard" element={<Protected><Blackboard /></Protected>} />
      <Route path="/blackboard/:taskId" element={<Protected><BlackboardTask /></Protected>} />
      <Route path="/team" element={<Protected><Team /></Protected>} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export default function App() {
  return (
    <div className="App">
      <BrowserRouter>
        <AuthProvider>
          <AppRoutes />
          <Toaster position="top-right" richColors />
        </AuthProvider>
      </BrowserRouter>
    </div>
  );
}
