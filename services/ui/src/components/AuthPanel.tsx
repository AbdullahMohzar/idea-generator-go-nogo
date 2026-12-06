import { motion } from "framer-motion";
import { Cpu, Database, Lock, LogIn, ShieldCheck, Sparkles, UserPlus } from "lucide-react";
import { useState, type FormEvent } from "react";
import { apiClient } from "../api/client";
import { fadeUpItem, staggerContainer } from "../motion/variants";
import type { AuthResponse } from "../types/api";

interface Props {
  onAuthenticated: (auth: AuthResponse) => void;
}

const CAPABILITIES = [
  { icon: <Database size={15} />, title: "1,782-Card Hybrid KB", detail: "HN + GitHub + YC with reranking" },
  { icon: <Cpu size={15} />, title: "Fine-Tuned QLoRA M10", detail: "Live Qwen2.5-1.5B GGUF scoring" },
  { icon: <ShieldCheck size={15} />, title: "Deterministic M11 Engine", detail: "4 hard gates + sensitivity check" },
  { icon: <Lock size={15} />, title: "Calico Network Isolation", detail: "Only M5 Tool Layer exits cluster" },
];

export function AuthPanel({ onAuthenticated }: Readonly<Props>) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const submitLabel = mode === "login" ? "Sign In" : "Register & Continue";

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const resp =
        mode === "register"
          ? await apiClient.register(email, password)
          : await apiClient.login(email, password);
      onAuthenticated(resp.data);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setLoading(false);
    }
  }

  function fillDemoCredentials() {
    setMode("login");
    setEmail("student_demo@nu.edu.pk");
    setPassword("Password123!");
    setError(null);
  }

  return (
    <div className="auth-hero">
      <motion.section
        className="card"
        initial={{ opacity: 0, x: -16 }}
        animate={{ opacity: 1, x: 0 }}
        transition={{ duration: 0.38, ease: [0.22, 1, 0.36, 1] }}
        style={{ display: "flex", flexDirection: "column", justifyContent: "space-between" }}
      >
        <div>
          <span className="badge badge-cache" style={{ marginBottom: 14 }}>
            <Sparkles size={13} aria-hidden="true" />
            <span>Multi-Agent Decision Support · M1–M14</span>
          </span>
          <h2
            className="hero-gradient-text"
            style={{ margin: "0 0 12px", fontSize: "1.8rem", lineHeight: 1.18 }}
          >
            Evidence-backed project selection tuned to your exact constraints.
          </h2>
          <p className="muted" style={{ fontSize: "0.94rem", lineHeight: 1.6 }}>
            Discover market gaps or validate your own idea with cited sources, challenger
            cross-examination, deterministic verdict gates, and instant What-If simulations.
          </p>
        </div>

        <motion.div
          className="grid-2"
          style={{ marginTop: 20 }}
          variants={staggerContainer}
          initial="hidden"
          animate="visible"
        >
          {CAPABILITIES.map((cap) => (
            <motion.div key={cap.title} className="card-subtle" variants={fadeUpItem}>
              <div className="row-gap" style={{ marginBottom: 5, fontWeight: 600 }}>
                {cap.icon}
                <span>{cap.title}</span>
              </div>
              <div className="muted" style={{ fontSize: "0.8rem" }}>
                {cap.detail}
              </div>
            </motion.div>
          ))}
        </motion.div>
      </motion.section>

      <motion.section
        className="card"
        initial={{ opacity: 0, x: 16 }}
        animate={{ opacity: 1, x: 0 }}
        transition={{ duration: 0.38, ease: [0.22, 1, 0.36, 1] }}
      >
        <div className="row-between" style={{ marginBottom: 18 }}>
          <div>
            <div className="eyebrow">Workspace Access</div>
            <h2 style={{ margin: 0 }}>{mode === "login" ? "Sign In" : "Create Account"}</h2>
          </div>
          <div className="auth-mode-switch" role="group" aria-label="Authentication mode">
            <button
              type="button"
              className={mode === "login" ? "auth-mode-btn active" : "auth-mode-btn"}
              onClick={() => setMode("login")}
            >
              {mode === "login" && (
                <motion.span
                  layoutId="authModePill"
                  className="nav-active-pill"
                  transition={{ type: "spring", stiffness: 420, damping: 34 }}
                />
              )}
              <span className="nav-item-label">
                <LogIn size={13} aria-hidden="true" />
                <span>Login</span>
              </span>
            </button>
            <button
              type="button"
              className={mode === "register" ? "auth-mode-btn active" : "auth-mode-btn"}
              onClick={() => setMode("register")}
            >
              {mode === "register" && (
                <motion.span
                  layoutId="authModePill"
                  className="nav-active-pill"
                  transition={{ type: "spring", stiffness: 420, damping: 34 }}
                />
              )}
              <span className="nav-item-label">
                <UserPlus size={13} aria-hidden="true" />
                <span>Register</span>
              </span>
            </button>
          </div>
        </div>

        {error && <div className="alert alert-error">{error}</div>}

        <form onSubmit={handleSubmit}>
          <label>
            <span>University / Email</span>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="student@nu.edu.pk"
            />
          </label>
          <label>
            <span>Password (min 8 chars)</span>
            <input
              type="password"
              required
              minLength={8}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="********"
            />
          </label>
          <div className="row-between" style={{ marginTop: 8 }}>
            <button type="button" className="chip-btn" onClick={fillDemoCredentials}>
              Fill Demo Account
            </button>
            <button className="primary" type="submit" disabled={loading}>
              {loading ? "Working..." : submitLabel}
            </button>
          </div>
        </form>
      </motion.section>
    </div>
  );
}
