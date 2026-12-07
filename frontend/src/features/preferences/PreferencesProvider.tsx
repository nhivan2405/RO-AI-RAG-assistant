import {
  createContext,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from 'react';

type Theme = 'light' | 'dark';
interface PreferencesContextValue {
  theme: Theme;
  setTheme: (theme: Theme) => void;
}
const PreferencesContext = createContext<PreferencesContextValue | null>(null);

function initialTheme(): Theme {
  const stored = localStorage.getItem('ro-ai-theme');
  if (stored === 'light' || stored === 'dark') return stored;
  return matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light';
}

export function PreferencesProvider({ children }: { children: ReactNode }) {
  const [theme, setTheme] = useState<Theme>(initialTheme);
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    localStorage.setItem('ro-ai-theme', theme);
  }, [theme]);
  return (
    <PreferencesContext.Provider value={{ theme, setTheme }}>
      {children}
    </PreferencesContext.Provider>
  );
}

export function usePreferences() {
  const context = useContext(PreferencesContext);
  if (!context) throw new Error('PreferencesProvider is required');
  return context;
}
