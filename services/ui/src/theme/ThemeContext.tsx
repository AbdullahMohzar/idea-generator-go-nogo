import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

export type ThemeId = "midnight" | "emerald" | "amber" | "daylight";

export interface ThemeMeta {
  id: ThemeId;
  label: string;
  swatch: string;
  mode: "dark" | "light";
  scene: {
    bg: number;
    primaryMesh: number;
    secondaryMesh: number;
    particles: number;
    ring: number;
  };
}

export const THEMES: Record<ThemeId, ThemeMeta> = {
  midnight: {
    id: "midnight",
    label: "Midnight",
    swatch: "#4f7cff",
    mode: "dark",
    scene: {
      bg: 0x070b18,
      primaryMesh: 0x5b8cff,
      secondaryMesh: 0xa78bfa,
      particles: 0x93c5fd,
      ring: 0x6366f1,
    },
  },
  emerald: {
    id: "emerald",
    label: "Emerald",
    swatch: "#10b981",
    mode: "dark",
    scene: {
      bg: 0x051412,
      primaryMesh: 0x10b981,
      secondaryMesh: 0x22d3ee,
      particles: 0x6ee7b7,
      ring: 0x14b8a6,
    },
  },
  amber: {
    id: "amber",
    label: "Amber",
    swatch: "#f59e0b",
    mode: "dark",
    scene: {
      bg: 0x140d07,
      primaryMesh: 0xf59e0b,
      secondaryMesh: 0xfb7185,
      particles: 0xfde68a,
      ring: 0xea580c,
    },
  },
  daylight: {
    id: "daylight",
    label: "Daylight",
    swatch: "#3730a3",
    mode: "light",
    scene: {
      bg: 0xeff4ff,
      primaryMesh: 0x3730a3,
      secondaryMesh: 0x0284c7,
      particles: 0x4f46e5,
      ring: 0x6366f1,
    },
  },
};

export const THEME_LIST: ThemeMeta[] = [
  THEMES.midnight,
  THEMES.emerald,
  THEMES.amber,
  THEMES.daylight,
];

interface ThemeContextValue {
  themeId: ThemeId;
  theme: ThemeMeta;
  setThemeId: (id: ThemeId) => void;
  enable3D: boolean;
  setEnable3D: (enabled: boolean) => void;
}

const THEME_STORAGE_KEY = "idea-validator-theme";
const FX_STORAGE_KEY = "idea-validator-3d";

const ThemeContext = createContext<ThemeContextValue | null>(null);

function readInitialTheme(): ThemeId {
  try {
    const saved = globalThis.localStorage?.getItem(THEME_STORAGE_KEY);
    if (saved && saved in THEMES) {
      return saved as ThemeId;
    }
  } catch {
    // Ignore storage access restrictions
  }
  return "midnight";
}

function readInitial3D(): boolean {
  try {
    const saved = globalThis.localStorage?.getItem(FX_STORAGE_KEY);
    if (saved === "false") return false;
  } catch {
    // Ignore storage access restrictions
  }
  return true;
}

export function ThemeProvider({ children }: Readonly<{ children: ReactNode }>) {
  const [themeId, setThemeIdState] = useState<ThemeId>(readInitialTheme);
  const [enable3D, setEnable3DState] = useState<boolean>(readInitial3D);

  useEffect(() => {
    document.documentElement.dataset.theme = themeId;
    document.documentElement.style.colorScheme = THEMES[themeId].mode;
    try {
      globalThis.localStorage?.setItem(THEME_STORAGE_KEY, themeId);
    } catch {
      // Ignore storage access restrictions
    }
  }, [themeId]);

  useEffect(() => {
    try {
      globalThis.localStorage?.setItem(FX_STORAGE_KEY, String(enable3D));
    } catch {
      // Ignore storage access restrictions
    }
  }, [enable3D]);

  const value = useMemo<ThemeContextValue>(
    () => ({
      themeId,
      theme: THEMES[themeId],
      setThemeId: setThemeIdState,
      enable3D,
      setEnable3D: setEnable3DState,
    }),
    [themeId, enable3D],
  );

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

export function useTheme(): ThemeContextValue {
  const ctx = useContext(ThemeContext);
  if (!ctx) {
    throw new Error("useTheme must be used inside ThemeProvider");
  }
  return ctx;
}
