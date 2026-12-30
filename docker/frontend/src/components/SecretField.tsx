import { useEffect, useRef, useState } from "react";
import { errorText, request } from "../api";

interface Props {
  value: string;
  onChange: (value: string) => void;
  hasSaved: boolean;
  savedUrl: string; // Where to get the saved password from while the button is held
  onError: (message: string) => void;
}

/** A password field with a button that shows the password while it's held. */
export default function SecretField({ value, onChange, hasSaved, savedUrl, onError }: Props) {
  const holding = useRef(false);
  const [visible, setVisible] = useState(false);
  const [saved, setSaved] = useState(""); // The saved password, only while it's being shown

  async function start() {
    if (holding.current) return;
    holding.current = true;
    if (!value && hasSaved) {
      try {
        const { password } = await request<{ password: string }>(savedUrl);
        if (!holding.current) return; // Let go before it arrived
        setSaved(password);
      } catch (err) {
        onError(errorText(err));
        return;
      }
    }
    setVisible(true);
  }

  function stop() {
    holding.current = false;
    setVisible(false);
    setSaved("");
  }

  useEffect(() => {
    window.addEventListener("blur", stop);
    return () => window.removeEventListener("blur", stop);
  }, []);

  return (
    <label className="field">Password
      <span className="secret">
        <input
          type={visible ? "text" : "password"}
          value={saved || value}
          readOnly={Boolean(saved)}
          onChange={(e) => onChange(e.target.value)}
          placeholder={hasSaved ? "••••••••" : ""}
          maxLength={255}
          autoComplete="new-password"
        />
        <button
          type="button"
          aria-label="Hold to show the password"
          title="Hold to show the password"
          onPointerDown={(e) => {
            if (e.button !== 0) return;
            e.currentTarget.setPointerCapture(e.pointerId); // Still notice letting go outside the button
            start();
          }}
          onPointerUp={stop}
          onPointerCancel={stop}
          onLostPointerCapture={stop}
          onBlur={stop}
          onKeyDown={(e) => { if (e.key === " " || e.key === "Enter") start(); }}
          onKeyUp={stop}
          onContextMenu={(e) => e.preventDefault()} // Long press on phones
        >
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="M2 12s3.6-6.5 10-6.5S22 12 22 12s-3.6 6.5-10 6.5S2 12 2 12z" />
            <circle cx="12" cy="12" r="3" />
          </svg>
        </button>
      </span>
      <span className="sub">{hasSaved ? "Type a new one to replace it." : "No password saved."}</span>
    </label>
  );
}
