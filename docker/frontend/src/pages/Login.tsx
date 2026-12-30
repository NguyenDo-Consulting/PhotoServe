import { useRef, useState, type FormEvent } from "react";
import { useNavigate, useSearchParams } from "react-router";
import { errorText, request } from "../api";
import { Message, useMessage } from "../components/Message";
import { SETTINGS_PAGES, SettingsHeading } from "../components/SettingsLayout";

export default function Login() {
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const input = useRef<HTMLInputElement>(null);
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, showMessage] = useMessage();

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    showMessage("Signing in...");
    try {
      await request("/api/login", "POST", { password });
      // Only go to a page on this list, so a crafted link can't send people elsewhere.
      const next = SETTINGS_PAGES.find((page) => page.path === params.get("next")) ?? SETTINGS_PAGES[0];
      navigate(next.path, { replace: true });
    } catch (err) {
      showMessage(errorText(err), true);
      setBusy(false);
      input.current?.select();
    }
  }

  return (
    <div className="wrap">
      <SettingsHeading />
      <form className="card" onSubmit={submit}>
        <h3>Sign in</h3>
        <p className="sub">Enter the password to change settings.</p>
        <label className="field">Password
          <input ref={input} type="password" value={password} onChange={(e) => setPassword(e.target.value)}
            required maxLength={128} autoComplete="current-password" autoFocus />
        </label>
        <div className="actions">
          <button type="submit" disabled={busy}>Sign in</button>
          <Message {...message} />
        </div>
      </form>
    </div>
  );
}
