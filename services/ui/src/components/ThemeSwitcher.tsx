import { Sparkles } from "lucide-react";
import { THEME_LIST, useTheme } from "../theme/ThemeContext";

export function ThemeSwitcher() {
  const { themeId, setThemeId, enable3D, setEnable3D } = useTheme();

  return (
    <fieldset
      className="theme-switcher-compact"
      aria-label="Theme and backdrop selector"
      style={{ border: 0, padding: 0, margin: 0 }}
    >
      <div className="theme-dot-group">
        {THEME_LIST.map((item) => {
          const active = item.id === themeId;
          return (
            <button
              key={item.id}
              type="button"
              data-testid={`theme-btn-${item.id}`}
              aria-pressed={active}
              aria-label={`Switch to ${item.label} theme`}
              className={active ? "theme-dot-btn active" : "theme-dot-btn"}
              onClick={() => setThemeId(item.id)}
              title={`${item.label} theme`}
            >
              <span
                className="theme-swatch"
                style={{ backgroundColor: item.swatch }}
                aria-hidden="true"
              />
              <span className="theme-dot-label">{item.label}</span>
            </button>
          );
        })}
      </div>

      <button
        type="button"
        data-testid="toggle-3d-btn"
        aria-pressed={enable3D}
        aria-label="Toggle 3D WebGL backdrop"
        className={enable3D ? "fx-toggle-btn active" : "fx-toggle-btn"}
        onClick={() => setEnable3D(!enable3D)}
        title="Toggle interactive 3D WebGL backdrop"
      >
        <Sparkles size={13} aria-hidden="true" />
        <span>3D</span>
      </button>
    </fieldset>
  );
}
