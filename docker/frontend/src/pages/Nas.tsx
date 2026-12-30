import { useEffect, useRef, useState, type FormEvent } from "react";
import { errorText, request, type NasSettings } from "../api";
import { Message, useMessage } from "../components/Message";
import SecretField from "../components/SecretField";

const EMPTY = { host: "", share: "", user: "", password: "", folders: "", skip: "" };

const toLines = (text: string) => text.split("\n").filter((line) => line.trim());

export default function Nas() {
  const formRef = useRef<HTMLFormElement>(null);
  const [form, setForm] = useState(EMPTY);
  const [hasPassword, setHasPassword] = useState(false);
  const [busy, setBusy] = useState(true);
  const [message, showMessage] = useMessage("Loading...");

  function fill(nas: NasSettings) {
    // The password stays empty, with dots standing in for a saved one until it's peeked at.
    setForm({
      host: nas.host, share: nas.share, user: nas.user, password: "",
      folders: nas.folders.join("\n"), skip: nas.skip.join("\n"),
    });
    setHasPassword(nas.has_password);
  }

  useEffect(() => {
    request<NasSettings>("/api/nas").then((nas) => {
      fill(nas);
      setBusy(false);
      showMessage("");
    }).catch((err) => showMessage(`Couldn't load settings: ${errorText(err)}`, true));
  }, []);

  function change(name: keyof typeof EMPTY, value: string) {
    setForm({ ...form, [name]: value });
    showMessage("Unsaved changes");
  }

  const toSend = () => ({ ...form, folders: toLines(form.folders), skip: toLines(form.skip) });

  async function save(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    showMessage("Checking the NAS...");
    try {
      fill(await request<NasSettings>("/api/nas", "PUT", toSend()));
      showMessage("Saved. Getting a new photo for Up next.");
    } catch (err) {
      showMessage(`Not saved: ${errorText(err)}`, true);
    }
    setBusy(false);
  }

  async function test() {
    if (!formRef.current!.reportValidity()) return;
    setBusy(true);
    showMessage("Testing...");
    try {
      const { protocol } = await request<{ protocol: string }>("/api/nas/test", "POST", toSend());
      showMessage(`Connected using ${protocol}, and all folders opened. Nothing saved yet.`);
    } catch (err) {
      showMessage(`Test failed: ${errorText(err)}`, true);
    }
    setBusy(false);
  }

  const plain = { autoCapitalize: "none", spellCheck: false };
  return (
    <form ref={formRef} className="card" autoComplete="off" onSubmit={save}>
      <h3>NAS</h3>
      <p className="sub">Where photos come from. Changes are checked against the NAS before they're saved.</p>
      <fieldset disabled={busy}>
        <label className="field">Address
          <input value={form.host} onChange={(e) => change("host", e.target.value)}
            required maxLength={255} placeholder="192.168.1.24" {...plain} />
        </label>
        <label className="field">Share name
          <input value={form.share} onChange={(e) => change("share", e.target.value)} required maxLength={255} {...plain} />
        </label>
        <label className="field">User name
          <input value={form.user} onChange={(e) => change("user", e.target.value)} maxLength={255} {...plain} />
          <span className="sub">Leave blank for guest access.</span>
        </label>
        <SecretField value={form.password} onChange={(value) => change("password", value)}
          hasSaved={hasPassword} savedUrl="/api/nas/password" onError={(text) => showMessage(text, true)} />
        <label className="field">Photo folders
          <textarea value={form.folders} onChange={(e) => change("folders", e.target.value)} required rows={6} {...plain} />
          <span className="sub">One per line, such as /Pixel 10/DCIM/Camera. Folders inside them are included.</span>
        </label>
        <div className="field">
          <label htmlFor="skip">Folders and files to skip</label>
          <details className="info">
            <summary aria-label="How skipping works" title="How skipping works">i</summary>
            <ul className="notice">
              <li>Enter the full name of a folder or file, not its path. For example, Screenshots skips
                /Pictures/Screenshots and everything in it.</li>
              <li>It applies to every folder or file with that name inside the photo folders.</li>
              <li>Part of a name doesn't match: Screenshots doesn't skip Screenshots 2024 or Screenshot_1.png.</li>
              <li>Capital letters don't matter.</li>
              <li>Names starting with a dot are always skipped.</li>
              <li>A folder listed under Photo folders is always used, even if its name is here.</li>
            </ul>
          </details>
          <textarea id="skip" value={form.skip} onChange={(e) => change("skip", e.target.value)} rows={4} {...plain} />
          <span className="sub">One name per line, such as Screenshots.</span>
        </div>
        <div className="actions">
          <button type="submit">Save</button>
          <button type="button" className="secondary" onClick={test}>Test connection</button>
          <Message {...message} />
        </div>
      </fieldset>
    </form>
  );
}
