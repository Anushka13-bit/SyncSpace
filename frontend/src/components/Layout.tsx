import { Link, NavLink, Outlet, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { NotificationBell } from "./NotificationBell";

export function Layout() {
  const { user, signOut } = useAuth();
  const navigate = useNavigate();

  const handleSignOut = async () => {
    await signOut();
    navigate("/login", { replace: true });
  };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <header className="border-b border-slate-800 bg-slate-900/80 backdrop-blur">
        <div className="mx-auto flex max-w-5xl items-center justify-between px-6 py-4">
          <div className="flex items-center gap-6">
            <Link to="/workspaces" className="text-lg font-bold tracking-tight text-white">
              SyncSpace
            </Link>
            <nav className="flex items-center gap-4 text-sm">
              <NavLink
                to="/workspaces"
                className={({ isActive }) =>
                  isActive
                    ? "font-medium text-emerald-400"
                    : "text-slate-400 hover:text-white"
                }
              >
                Workspaces
              </NavLink>
              <NavLink
                to="/profile"
                className={({ isActive }) =>
                  isActive
                    ? "font-medium text-emerald-400"
                    : "text-slate-400 hover:text-white"
                }
              >
                Profile
              </NavLink>
            </nav>
          </div>

          <div className="flex items-center gap-4">
            <NotificationBell />
            <span className="hidden text-xs text-slate-400 sm:inline">
              {user?.email}
            </span>
            <button
              type="button"
              onClick={handleSignOut}
              className="rounded-lg border border-slate-700 px-3 py-1.5 text-xs font-medium text-slate-200 hover:border-slate-500 hover:bg-slate-800"
            >
              Sign out
            </button>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-5xl px-6 py-8">
        <Outlet />
      </main>
    </div>
  );
}
