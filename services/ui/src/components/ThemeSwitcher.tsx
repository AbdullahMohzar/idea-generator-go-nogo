import { Sparkles } from "lucide-react";
import { THEME_LIST, useTheme } from "../theme/ThemeContext";

export function ThemeSwitcher() {
  const { themeId, setThemeId, enable3D, setEnable3D } = useTheme();

  return (
    <fieldset
      className="theme-bar"
      aria-label="Theme selector"
      style={{ border: 0, padding: 0, margin: 0 }}
    >
      <div className="theme-pills">
        {THEME_LIST.map((item) => {
          const active = item.id === themeId;
          return (
            <button
              key={item.id}
              type="button"
              data-testid={`theme-btn-${item.id}`}
              aria-pressed={active}
              className={active ? "theme-pill active" : "theme-pill"}
              onClick={() => setThemeId(item.id)}
              title={`Switch to ${item.label} theme`}
            >
              <span
                className="theme-swatch"
                style={{ backgroundColor: item.swatch }}
                aria-hidden="true"
              />
              <span>{item.label}</span>
            </button>
          );
        })}
      </div>

      <button
        type="button"
        data-testid="toggle-3d-btn"
        aria-pressed={enable3D}
        className={enable3D ? "theme-pill active" : "theme-pill"}
        onClick={() => setEnable3D(!enable3D)}
        title="Toggle interactive 3D WebGL backdrop"
      >
        <Sparkles size={14} aria-hidden="true" />
        <span>{enable3D ? "3D On" : "3D Off"}</span>
      </button>
    </fieldset>
  );
}
