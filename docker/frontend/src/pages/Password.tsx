import { useEffect, useRef, useState, type FormEvent, type SyntheticEvent } from "react";
import { useNavigate } from "react-router";
import { errorText, request } from "../api";
import { Message, useMessage } from "../components/Message";
import { useSettings } from "../components/SettingsLayout";

const EMPTY = { old: "", new: "", verify: "" };

export default function Password() {
  const navigate = useNavigate();
  const { session, reloadSession } = useSettings();
  const creating = !session.is_set;
  const [form, setForm] = useState(EMPTY);
  const [busy, setBusy] = useState(false);
  const [message, showMessage] = useMessage();
  const verify = useRef<HTMLInputElement>(null);

  // The verify field has to be typed, so a typo in the new password can't be copied into it.
  // Listens directly because React's onBeforeInput doesn't say whether text was pasted.
  useEffect(() => {
    const input = verify.current!;
    const block = (event: InputEvent) => {
      if (["insertFromPaste", "insertFromDrop"].includes(event.inputType)) event.preventDefault();
    };
    input.addEventListener("beforeinput", block);
    return () => input.removeEventListener("beforeinput", block);
  }, []);
  const prevent = (event: SyntheticEvent) => event.preventDefault();

  function change(name: keyof typeof EMPTY, value: string) {
    setForm({ ...form, [name]: value });
    showMessage("");
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (form.new !== form.verify) {
      showMessage("The new passwords don't match", true);
      return;
    }
    setBusy(true);
    showMessage("Saving...");
    try {
      await request("/api/password", "POST", form);
      if (creating) {
        await reloadSession();
        navigate("/settings/wake", { replace: true });
        return;
      }
      setForm(EMPTY);
      showMessage("Password changed");
    } catch (err) {
      showMessage(`Not saved: ${errorText(err)}`, true);
    }
    setBusy(false);
  }

  return (
    <form className="card" onSubmit={submit}>
      <h3>{creating ? "Create a password" : "Change password"}</h3>
      <p className="sub">
        {creating
          ? "You'll need it to change settings. The dashboard stays open to everyone on your network."
          : "Everyone else who is signed in will have to sign in again."}
      </p>
      {!creating && (
        <label className="field">Old password
          <input type="password" value={form.old} onChange={(e) => change("old", e.target.value)}
            required maxLength={128} autoComplete="current-password" />
        </label>
      )}
      <label className="field">New password
        <input type="password" value={form.new} onChange={(e) => change("new", e.target.value)}
          required minLength={8} maxLength={128} autoComplete="new-password" />
        <span className="sub">At least 8 characters.</span>
      </label>
      <label className="field">Verify password
        <input ref={verify} type="password" value={form.verify} onChange={(e) => change("verify", e.target.value)}
          onCopy={prevent} onCut={prevent} onPaste={prevent} onDrop={prevent}
          required maxLength={128} autoComplete="new-password" />
        <span className="sub">Type it again. Pasting is turned off here.</span>
      </label>
      <div className="actions">
        <button type="submit" disabled={busy}>Save</button>
        <Message {...message} />
      </div>
    </form>
  );
}
