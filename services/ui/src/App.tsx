import { useState } from "react";
import { apiClient, getApiBaseUrl } from "./api/client";
import { AgentOpsView } from "./components/AgentOpsView";
import { AuthPanel } from "./components/AuthPanel";
import { DiscoverView } from "./components/DiscoverView";
import { ErrorBoundary } from "./components/ErrorBoundary";
import { HistoryCompareView } from "./components/HistoryCompareView";
import { ProfileView } from "./components/ProfileView";
import { ValidateView } from "./components/ValidateView";
import type { AuthResponse, StudentProfile, StudentProfileUpdate } from "./types/api";

type Tab = "discover" | "validate" | "profile" | "history" | "agentops";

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
    <ErrorBoundary>
      <div className="app-shell">
        <header className="topbar">
          <div className="brand">
            <h1>Idea Generator with Go / No-Go</h1>
            <p>
              API: <code>{getApiBaseUrl()}</code>
              {userEmail ? ` · Signed in as ${userEmail}` : ""}
            </p>
          </div>
          {token && (
            <nav className="nav-tabs">
              {(["discover", "validate", "profile", "history", "agentops"] as Tab[]).map((t) => (
                <button
                  key={t}
                  type="button"
                  className={activeTab === t ? "tab-btn active" : "tab-btn"}
                  onClick={() => setActiveTab(t)}
                >
                  {t === "agentops"
                    ? "AgenticOps"
                    : t.charAt(0).toUpperCase() + t.slice(1)}
                </button>
              ))}
              <button
                type="button"
                onClick={() => {
                  setToken(null);
                  setProfile(null);
                }}
              >
                Sign Out
              </button>
            </nav>
          )}
        </header>

        {!token || !profile ? (
          <AuthPanel onAuthenticated={handleAuthenticated} />
        ) : (
          <>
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
          </>
        )}
      </div>
    </ErrorBoundary>
  );
}
export default App;
