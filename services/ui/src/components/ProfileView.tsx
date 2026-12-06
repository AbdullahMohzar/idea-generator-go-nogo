import { RefreshCw, Save, Zap } from "lucide-react";
import { useState, type FormEvent } from "react";
import type { ComputeTier, GoalType, StudentProfile, StudentProfileUpdate } from "../types/api";

interface Props {
  profile: StudentProfile;
  cacheHeader: string | null;
  onSave: (patch: StudentProfileUpdate) => Promise<void>;
  onRefresh: () => Promise<void>;
}

export function ProfileView({
  profile,
  cacheHeader,
  onSave,
  onRefresh,
}: Readonly<Props>) {
  const [skillsText, setSkillsText] = useState(profile.skills.join(", "));
  const [hoursPerWeek, setHoursPerWeek] = useState(String(profile.hours_per_week));
  const [weeksAvailable, setWeeksAvailable] = useState(String(profile.weeks_available));
  const [teamSize, setTeamSize] = useState(String(profile.team_size));
  const [compute, setCompute] = useState<ComputeTier>(profile.compute);
  const [goal, setGoal] = useState<GoalType>(profile.goal);
  const [interestsText, setInterestsText] = useState(profile.interests.join(", "));
  const [saving, setSaving] = useState(false);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const totalHours =
    (Number(hoursPerWeek) || 0) * (Number(weeksAvailable) || 0) * (Number(teamSize) || 1);

  const skillChips = skillsText
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setStatusMsg(null);
    try {
      await onSave({
        skills: skillChips,
        hours_per_week: Number(hoursPerWeek),
        weeks_available: Number(weeksAvailable),
        team_size: Number(teamSize),
        compute,
        goal,
        interests: interestsText
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
      });
      setStatusMsg("Profile saved. Subsequent verdicts use the new profile version.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="card">
      <div className="view-header">
        <div>
          <div className="eyebrow">M2 Constraints &amp; Redis Cache</div>
          <h2 style={{ margin: 0 }}>Student Profile (U1)</h2>
          <p className="muted" style={{ margin: "4px 0 0" }}>
            Total team capacity: <strong>{totalHours.toFixed(0)} hours</strong> · Profile{" "}
            <strong className="mono-num">v{profile.profile_version}</strong>
          </p>
        </div>
        <div className="row-gap">
          {cacheHeader && (
            <span className="badge badge-cache mono-num">
              <Zap size={12} aria-hidden="true" />
              <span>X-Cache: {cacheHeader}</span>
            </span>
          )}
          <button type="button" onClick={() => void onRefresh()}>
            <RefreshCw size={14} aria-hidden="true" />
            <span>Reload Profile</span>
          </button>
        </div>
      </div>

      {skillChips.length > 0 && (
        <div className="row-gap" style={{ marginBottom: 16 }}>
          {skillChips.map((sk) => (
            <span key={sk} className="badge badge-cache">
              {sk}
            </span>
          ))}
        </div>
      )}

      {statusMsg && <div className="alert">{statusMsg}</div>}

      <form onSubmit={handleSubmit}>
        <div className="grid-2">
          <label>
            <span>Skills (comma-separated)</span>
            <input value={skillsText} onChange={(e) => setSkillsText(e.target.value)} />
          </label>
          <label>
            <span>Interests / Niches (comma-separated)</span>
            <input value={interestsText} onChange={(e) => setInterestsText(e.target.value)} />
          </label>
          <label>
            <span>Hours per Week</span>
            <input
              type="number"
              min={1}
              max={168}
              value={hoursPerWeek}
              onChange={(e) => setHoursPerWeek(e.target.value)}
            />
          </label>
          <label>
            <span>Weeks Available</span>
            <input
              type="number"
              min={1}
              max={260}
              value={weeksAvailable}
              onChange={(e) => setWeeksAvailable(e.target.value)}
            />
          </label>
          <label>
            <span>Team Size</span>
            <input
              type="number"
              min={1}
              max={50}
              value={teamSize}
              onChange={(e) => setTeamSize(e.target.value)}
            />
          </label>
          <label>
            <span>Compute Tier</span>
            <select value={compute} onChange={(e) => setCompute(e.target.value as ComputeTier)}>
              <option value="laptop">Laptop (CPU)</option>
              <option value="free_gpu">Free GPU (Kaggle / Colab)</option>
              <option value="paid">Paid Cloud GPU</option>
            </select>
          </label>
          <label>
            <span>Goal (Determines Verdict Weights)</span>
            <select value={goal} onChange={(e) => setGoal(e.target.value as GoalType)}>
              <option value="portfolio">Portfolio (15/15/15/25/10/20)</option>
              <option value="startup">Startup (25/20/20/15/15/5)</option>
              <option value="course_project">Course Project (10/10/15/35/10/20)</option>
            </select>
          </label>
        </div>
        <button className="primary" type="submit" disabled={saving}>
          <Save size={15} aria-hidden="true" />
          <span>{saving ? "Saving..." : "Save Profile"}</span>
        </button>
      </form>
    </div>
  );
}
