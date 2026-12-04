import { useState, type FormEvent } from "react";
import type { ComputeTier, GoalType, StudentProfile, StudentProfileUpdate } from "../types/api";

interface Props {
  profile: StudentProfile;
  cacheHeader: string | null;
  onSave: (patch: StudentProfileUpdate) => Promise<void>;
  onRefresh: () => Promise<void>;
}

export function ProfileView({ profile, cacheHeader, onSave, onRefresh }: Props) {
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

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setSaving(true);
    setStatusMsg(null);
    try {
      await onSave({
        skills: skillsText
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean),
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
      <div className="row-between" style={{ marginBottom: 12 }}>
        <div>
          <h2 style={{ margin: 0 }}>Student Profile (U1)</h2>
          <p className="muted" style={{ margin: "4px 0 0" }}>
            Total team capacity: <strong>{totalHours.toFixed(0)} hours</strong> · Profile{" "}
            <strong>v{profile.profile_version}</strong>
          </p>
        </div>
        <div className="row-gap">
          {cacheHeader && <span className="badge badge-cache">X-Cache: {cacheHeader}</span>}
          <button type="button" onClick={() => void onRefresh()}>
            Reload Profile
          </button>
        </div>
      </div>

      {statusMsg && <div className="alert">{statusMsg}</div>}

      <form onSubmit={handleSubmit}>
        <div className="grid-2">
          <label>
            Skills (comma-separated)
            <input value={skillsText} onChange={(e) => setSkillsText(e.target.value)} />
          </label>
          <label>
            Interests / Niches (comma-separated)
            <input value={interestsText} onChange={(e) => setInterestsText(e.target.value)} />
          </label>
          <label>
            Hours per Week
            <input
              type="number"
              min={1}
              max={168}
              value={hoursPerWeek}
              onChange={(e) => setHoursPerWeek(e.target.value)}
            />
          </label>
          <label>
            Weeks Available
            <input
              type="number"
              min={1}
              max={260}
              value={weeksAvailable}
              onChange={(e) => setWeeksAvailable(e.target.value)}
            />
          </label>
          <label>
            Team Size
            <input
              type="number"
              min={1}
              max={50}
              value={teamSize}
              onChange={(e) => setTeamSize(e.target.value)}
            />
          </label>
          <label>
            Compute Tier
            <select value={compute} onChange={(e) => setCompute(e.target.value as ComputeTier)}>
              <option value="laptop">Laptop (CPU)</option>
              <option value="free_gpu">Free GPU (Kaggle / Colab)</option>
              <option value="paid">Paid Cloud GPU</option>
            </select>
          </label>
          <label>
            Goal (Determines Verdict Weights)
            <select value={goal} onChange={(e) => setGoal(e.target.value as GoalType)}>
              <option value="portfolio">Portfolio (15/15/15/25/10/20)</option>
              <option value="startup">Startup (25/20/20/15/15/5)</option>
              <option value="course_project">Course Project (10/10/15/35/10/20)</option>
            </select>
          </label>
        </div>
        <button className="primary" type="submit" disabled={saving}>
          {saving ? "Saving..." : "Save Profile"}
        </button>
      </form>
    </div>
  );
}
