import { AnimatePresence, MotionConfig, motion } from "framer-motion";
import { useState } from "react";
import { apiClient, getApiBaseUrl } from "./api/client";
import { AgentOpsView } from "./components/AgentOpsView";
import { AuthPanel } from "./components/AuthPanel";
import { DiscoverView } from "./components/DiscoverView";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { HistoryCompareView } from "./components/HistoryCompareView";
import { Navbar, type NavTab } from "./components/Navbar";
import { ProfileView } from "./components/ProfileView";
import { ThreeBackground } from "./components/ThreeBackground";
import { ValidateView } from "./components/ValidateView";
import { pageTransition } from "./motion/variants";
import { ThemeProvider } from "./theme/ThemeContext";
import type { AuthResponse, StudentProfile, StudentProfileUpdate } from "./types/api";

export function App() {
  const [token, setToken] = useState<string | null>(null);
  const [userEmail, setUserEmail] = useState<string>("");
  const [profile, setProfile] = useState<StudentProfile | null>(null);
  const [profileCacheHeader, setProfileCacheHeader] = useState<string | null>(null);
  const [activeTab, setActiveTab] = useState<NavTab>("validate");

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

  function handleSignOut() {
    setToken(null);
    setProfile(null);
    setUserEmail("");
  }

  const isAuthenticated = Boolean(token && profile);

  return (
    <ThemeProvider>
      <MotionConfig reducedMotion="user">
        <ErrorBoundary>
          <ThreeBackground />
          <Navbar
            isAuthenticated={isAuthenticated}
            userEmail={userEmail}
            activeTab={activeTab}
            onSelectTab={setActiveTab}
            onSignOut={handleSignOut}
          />
          <div className="app-shell">
            {!token || !profile ? (
              <AuthPanel onAuthenticated={handleAuthenticated} />
            ) : (
              <AnimatePresence mode="wait">
                <motion.main
                  key={activeTab}
                  initial={pageTransition.initial}
                  animate={pageTransition.animate}
                  exit={pageTransition.exit}
                  transition={pageTransition.transition}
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

            <footer className="app-footer">
              <div className="row-gap">
                <span className="live-dot" aria-hidden="true" />
                <span>
                  API: <code>{getApiBaseUrl()}</code>
                </span>
              </div>
              <div className="row-gap">
                <span>M10: Qwen2.5-1.5B Q4_K_M GGUF</span>
                <span aria-hidden="true">·</span>
                <span>M14: Kubernetes + Calico Isolated</span>
              </div>
            </footer>
          </div>
        </ErrorBoundary>
      </MotionConfig>
    </ThemeProvider>
  );
}

export default App;
