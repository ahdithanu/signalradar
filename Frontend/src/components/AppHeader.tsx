import { Radar, LayoutDashboard, BarChart3, Settings, Moon, Sun, LogOut, Building2 } from "lucide-react";
import { NavLink } from "./NavLink";
import { useState } from "react";
import { useAuth } from "@/auth/AuthProvider";
import { useWorkspace } from "@/auth/WorkspaceProvider";
import { setTheme } from "@/lib/theme";

// One icon size for every header control, so nav and actions line up.
const ICON = 14;

const NAV_ITEMS = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard },
  { to: "/analytics", label: "Analytics", icon: BarChart3 },
  { to: "/settings", label: "Settings", icon: Settings },
];

const iconButton =
  "h-8 w-8 inline-flex items-center justify-center rounded-md transition-colors text-muted-foreground hover:text-foreground hover:bg-secondary";

const AppHeader = () => {
  const { user, signOut } = useAuth();
  const { workspaces, activeWorkspaceId, clearWorkspace } = useWorkspace();

  const activeWorkspace = workspaces.find((w) => w.id === activeWorkspaceId);

  const [dark, setDark] = useState(() =>
    typeof window !== "undefined" && document.documentElement.classList.contains("dark")
  );

  const toggleDark = () => {
    const next = !dark;
    setDark(next);
    setTheme(next);
  };

  const handleSignOut = async () => {
    await signOut();
  };

  return (
    <header className="border-b bg-card px-4 md:px-6 h-12 flex items-center justify-between gap-3">
      <div className="flex items-center gap-2 min-w-0">
        <Radar size={18} className="text-primary shrink-0" aria-hidden="true" />
        <span className="text-sm font-semibold text-foreground whitespace-nowrap">Signal Radar</span>
        <span className="hidden md:inline text-xs text-muted-foreground whitespace-nowrap">GTM Intelligence</span>
      </div>
      <div className="flex items-center gap-1 sm:gap-2">
        {/* Labels collapse to icons below 640px; aria-label keeps each link named. */}
        <nav aria-label="Main" className="flex items-center gap-1">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              aria-label={label}
              title={label}
              className="h-8 inline-flex items-center gap-1.5 px-2 sm:px-3 rounded-md text-xs transition-colors text-muted-foreground hover:text-foreground hover:bg-secondary"
              activeClassName="bg-secondary text-foreground font-medium"
            >
              <Icon size={ICON} aria-hidden="true" />
              <span className="hidden sm:inline">{label}</span>
            </NavLink>
          ))}
        </nav>

        {/* Workspace indicator */}
        {activeWorkspace && workspaces.length > 1 && (
          <button
            onClick={clearWorkspace}
            className="h-8 inline-flex items-center gap-1.5 px-2 rounded-md text-xs text-muted-foreground hover:text-foreground hover:bg-secondary transition-colors"
            title={`Switch workspace (${activeWorkspace.name})`}
            aria-label={`Switch workspace (${activeWorkspace.name})`}
          >
            <Building2 size={ICON} aria-hidden="true" />
            <span className="hidden sm:inline max-w-[100px] truncate">{activeWorkspace.name}</span>
          </button>
        )}

        <button onClick={toggleDark} className={iconButton} aria-label="Toggle dark mode">
          {dark ? <Sun size={ICON} /> : <Moon size={ICON} />}
        </button>

        {/* Sign out */}
        {user && (
          <button
            onClick={handleSignOut}
            className={iconButton}
            aria-label="Sign out"
            title={user.email || "Sign out"}
          >
            <LogOut size={ICON} />
          </button>
        )}
      </div>
    </header>
  );
};

export default AppHeader;
