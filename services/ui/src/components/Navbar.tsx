import { motion } from "framer-motion";
import {
  Activity,
  Compass,
  GitCompare,
  Layers,
  LogOut,
  ShieldCheck,
  User,
} from "lucide-react";
import type { ReactNode } from "react";
import { ThemeSwitcher } from "./ThemeSwitcher";

export type NavTab = "discover" | "validate" | "profile" | "history" | "agentops";

export const NAV_ITEMS: { id: NavTab; label: string; icon: ReactNode }[] = [
  { id: "discover", label: "Discover", icon: <Compass size={15} aria-hidden="true" /> },
  { id: "validate", label: "Validate", icon: <ShieldCheck size={15} aria-hidden="true" /> },
  { id: "profile", label: "Profile", icon: <User size={15} aria-hidden="true" /> },
  { id: "history", label: "History", icon: <GitCompare size={15} aria-hidden="true" /> },
  { id: "agentops", label: "AgenticOps", icon: <Activity size={15} aria-hidden="true" /> },
];

interface NavbarProps {
  isAuthenticated: boolean;
  userEmail: string;
  activeTab: NavTab;
  onSelectTab: (tab: NavTab) => void;
  onSignOut: () => void;
}

export function Navbar({
  isAuthenticated,
  userEmail,
  activeTab,
  onSelectTab,
  onSignOut,
}: Readonly<NavbarProps>) {
  const initial = userEmail ? userEmail[0].toUpperCase() : "S";

  return (
    <motion.header
      className="navbar"
      initial={{ opacity: 0, y: -14 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.35, ease: [0.22, 1, 0.36, 1] }}
    >
      <div className="navbar-inner">
        <div className="navbar-brand">
          <div className="brand-emblem" aria-hidden="true">
            <Layers size={19} />
          </div>
          <div className="brand-text">
            <div className="brand-title-row">
              <span className="brand-name">IdeaGate</span>
              <span className="brand-pill">Go / No-Go</span>
            </div>
            <span className="brand-sub">Multi-Agent Decision Engine</span>
          </div>
        </div>

        {isAuthenticated && (
          <nav className="nav-rail" aria-label="Primary sections">
            {NAV_ITEMS.map((item) => {
              const active = activeTab === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  data-testid={`nav-tab-${item.id}`}
                  aria-current={active ? "page" : undefined}
                  className={active ? "nav-item active" : "nav-item"}
                  onClick={() => onSelectTab(item.id)}
                >
                  {active && (
                    <motion.span
                      layoutId="navActivePill"
                      className="nav-active-pill"
                      transition={{ type: "spring", stiffness: 420, damping: 34 }}
                    />
                  )}
                  <span className="nav-item-label">
                    {item.icon}
                    <span>{item.label}</span>
                  </span>
                </button>
              );
            })}
          </nav>
        )}

        <div className="navbar-actions">
          <ThemeSwitcher />
          {isAuthenticated && (
            <div className="account-actions">
              <div className="user-pill" title={userEmail}>
                <span className="user-avatar" aria-hidden="true">
                  {initial}
                </span>
                <span className="user-email">{userEmail}</span>
              </div>
              <button
                type="button"
                className="signout-btn"
                onClick={onSignOut}
                aria-label="Sign Out"
              >
                <LogOut size={14} aria-hidden="true" />
                <span>Sign Out</span>
              </button>
            </div>
          )}
        </div>
      </div>
    </motion.header>
  );
}
