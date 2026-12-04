import { AnimatePresence, MotionConfig, motion } from "framer-motion";
import {
  Activity,
  Compass,
  GitCompare,
  Layers,
  LogOut,
  ShieldCheck,
  User,
} from "lucide-react";
import { useState, type ReactNode } from "react";
import { apiClient, getApiBaseUrl } from "./api/client";
import { AgentOpsView } from "./components/AgentOpsView";
import { AuthPanel } from "./components/AuthPanel";
import { DiscoverView } from "./components/DiscoverView";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { HistoryCompareView } from "./components/HistoryCompareView";
import { ProfileView } from "./components/ProfileView";
import { ThemeSwitcher } from "./components/ThemeSwitcher";
import { ThreeBackground } from "./components/ThreeBackground";
import { ValidateView } from "./components/ValidateView";
import { ThemeProvider } from "./theme/ThemeContext";
import type { AuthResponse, StudentProfile, StudentProfileUpdate } from "./types/api";

type Tab = "discover" | "validate" | "profile" | "history" | "agentops";

const TAB_ITEMS: { id: Tab; label: string; icon: ReactNode }[] = [
  { id: "discover", label: "Discover", icon: <Compass size={15} /> },
  { id: "validate", label: "Validate", icon: <ShieldCheck size={15} /> },
  { id: "profile", label: "Profile", icon: <User size={15} /> },
  { id: "history", label: "History", icon: <GitCompare size={15} /> },
  { id: "agentops", label: "AgenticOps", icon: <Activity size={15} /> },
];

export function App() {
  const [token, setToken] = useState<string | null>(null);
  const [userEmail, setUserEmail] = useState<string>("");
  const [profile, setProfile] = useState<StudentProfile | null>(null);
  const [profileCacheHeader, setProfileCacheHeader] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<Tab>("validate");

  function handleAuthenticated(auth: AuthResponse) {
    setToken(auth.access_token);
    setUserEmail(auth.user.email);
    setProfile(auth.profile);
    setProfileCacheHeader(null);
  }

  async function refreshProfile() {
    if (!token) return;
    const { data, cacheHeader } = await apiClient.getProfile(token);
    setProfile(data);
    setProfileCacheHeader(cacheHeader);
  }

  async function saveProfile(patch: StudentProfileUpdate) {
    if (!token) return;
    const { data } = await apiClient.updateProfile(token, patch);
    setProfile(data);
    setProfileCacheHeader("MISS");
  }

  return (
    <ThemeProvider>
      <MotionConfig reducedMotion="user">
        <ErrorBoundary>
          <ThreeBackground />
          <div className="app-shell">
            <motion.header
              className="topbar"
              initial={{ opacity: 0, y: -12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.35 }}
            >
              <div className="brand-wrap">
                <div className="brand-emblem" aria-hidden="true">
                  <Layers size={20} />
                </div>
                <div className="brand">
                  <h1>Idea Generator with Go / No-Go</h1>
                  <p>
                    <span className="live-dot" aria-hidden="true" />
                    <span>
                      API: <code>{getApiBaseUrl()}</code>
                    </span>
                    {userEmail ? <span>· Signed in as {userEmail}</span> : null}
                  </p>
                </div>
              </div>

              <div className="topbar-controls">
                <ThemeSwitcher />
                {token && (
                  <nav className="nav-tabs" aria-label="Primary sections">
                    {TAB_ITEMS.map((item) => {
                      const active = activeTab === item.id;
                      return (
                        <button
                          key={item.id}
                          type="button"
                          className={active ? "tab-btn active" : "tab-btn"}
                          onClick={() => setActiveTab(item.id)}
                        >
                          {active && (
                            <motion.span
                              layoutId="activeTabPill"
                              className="tab-active-bg"
                              transition={{ type: "spring", stiffness: 380, damping: 32 }}
                            />
                          )}
                          <span className="tab-label">
                            {item.icon}
                            <span>{item.label}</span>
                          </span>
                        </button>
                      );
                    })}
                    <button
                      type="button"
                      onClick={() => {
                        setToken(null);
                        setProfile(null);
                        setUserEmail("");
                      }}
                    >
                      <LogOut size={15} aria-hidden="true" />
                      <span>Sign Out</span>
                    </button>
                  </nav>
                )}
              </div>
            </motion.header>

            {!token || !profile ? (
              <AuthPanel onAuthenticated={handleAuthenticated} />
            ) : (
              <AnimatePresence mode="wait">
                <motion.main
                  key={activeTab}
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={{ opacity: 0, y: -8 }}
                  transition={{ duration: 0.22 }}
                >
                  {activeTab === "discover" && <DiscoverView token={token} />}
                  {activeTab === "validate" && <ValidateView token={token} />}
                  {activeTab === "profile" && (
                    <ProfileView
                      profile={profile}
                      cacheHeader={profileCacheHeader}
                      onSave={saveProfile}
                      onRefresh={refreshProfile}
                    />
                  )}
                  {activeTab === "history" && <HistoryCompareView token={token} />}
                  {activeTab === "agentops" && <AgentOpsView token={token} />}
                </motion.main>
              </AnimatePresence>
            )}
          </div>
        </ErrorBoundary>
      </MotionConfig>
    </ThemeProvider>
  );
}

export default App;
