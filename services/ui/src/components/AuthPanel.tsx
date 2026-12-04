import { useState, type FormEvent } from "react";
import { apiClient } from "../api/client";
import type { AuthResponse } from "../types/api";

interface Props {
  onAuthenticated: (auth: AuthResponse) => void;
}

export function AuthPanel({ onAuthenticated }: Props) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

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

  return (
    <div className="card" style={{ maxWidth: 460, margin: "40px auto" }}>
      <div className="row-between" style={{ marginBottom: 14 }}>
        <h2 style={{ margin: 0 }}>{mode === "login" ? "Sign In" : "Create Account"}</h2>
        <div className="row-gap">
          <button
            type="button"
            className={mode === "login" ? "tab-btn active" : "tab-btn"}
            onClick={() => setMode("login")}
          >
            Login
          </button>
          <button
            type="button"
            className={mode === "register" ? "tab-btn active" : "tab-btn"}
            onClick={() => setMode("register")}
          >
            Register
          </button>
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}

      <form onSubmit={handleSubmit}>
        <label>
          University / Email
          <input
            type="email"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="student@nu.edu.pk"
          />
        </label>
        <label>
          Password (min 8 chars)
          <input
            type="password"
            required
            minLength={8}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="********"
          />
        </label>
        <button className="primary" type="submit" disabled={loading}>
          {loading ? "Working..." : mode === "login" ? "Sign In" : "Register & Continue"}
        </button>
      </form>
    </div>
  );
}
