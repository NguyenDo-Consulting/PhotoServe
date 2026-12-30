import { useCallback, useEffect, useState } from "react";
import { Link, Navigate, NavLink, Outlet, useLocation, useOutletContext } from "react-router";
import { errorText, request, type Session } from "../api";

export const SETTINGS_PAGES = [
  { path: "/settings/wake", name: "Wake hours" },
  { path: "/settings/nas", name: "NAS" },
  { path: "/settings/password", name: "Password" },
];

interface SettingsContext {
  session: Session;
  reloadSession: () => Promise<void>;
}

export const useSettings = () => useOutletContext<SettingsContext>();

/** The heading and tabs around every settings page. Asks for the password first. */
export default function SettingsLayout() {
  const { pathname } = useLocation();
  const [session, setSession] = useState<Session>();
  const [error, setError] = useState("");

  const reloadSession = useCallback(async () => {
    try {
      setSession(await request<Session>("/api/password"));
      setError("");
    } catch (err) {
      setError(`Couldn't load: ${errorText(err)}`);
    }
  }, []);

  useEffect(() => { reloadSession(); }, [reloadSession]);

  if (session && !session.is_set && pathname !== "/settings/password") {
    return <Navigate to="/settings/password" replace />; // Create one first
  }
  if (session?.is_set && !session.signed_in) {
    return <Navigate to={`/login?next=${encodeURIComponent(pathname)}`} replace />;
  }

  return (
    <div className="wrap">
      <SettingsHeading />
      {session?.is_set && (
        <nav className="tabs">
          {SETTINGS_PAGES.map(({ path, name }) => <NavLink key={path} to={path}>{name}</NavLink>)}
        </nav>
      )}
      {error && <div className="error">{error}</div>}
      {session && <Outlet context={{ session, reloadSession } satisfies SettingsContext} />}
    </div>
  );
}

export function SettingsHeading() {
  return (
    <div className="top">
      <h2>Settings</h2>
      <Link to="/">Back to dashboard</Link>
    </div>
  );
}
