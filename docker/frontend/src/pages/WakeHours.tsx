import { useEffect, useState, type FormEvent } from "react";
import { errorText, request, type WakeDay } from "../api";
import { Message, useMessage } from "../components/Message";

const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];
const DAY_MINUTES = 1440;
const MIN_AWAKE = 60; // Keeps the two handles from sitting on top of each other

function formatTime(minutes: number): string {
  if (minutes % DAY_MINUTES === 0) return "Midnight";
  const hour = Math.floor(minutes / 60);
  return `${hour % 12 || 12}:${String(minutes % 60).padStart(2, "0")} ${hour < 12 ? "AM" : "PM"}`;
}

function describe({ enabled, start, end }: WakeDay): string {
  if (!enabled) return "Asleep all day";
  if (start === 0 && end === DAY_MINUTES) return "Awake all day";
  return `${formatTime(start)} to ${formatTime(end)}`;
}

function Day({ name, day, onChange }: { name: string; day: WakeDay; onChange: (day: WakeDay) => void }) {
  const slider = { type: "range", min: 0, max: DAY_MINUTES, step: 15, disabled: !day.enabled };
  return (
    <div className={day.enabled ? "day" : "day off"}>
      <div className="day-head">
        <label>
          <input type="checkbox" checked={day.enabled} onChange={(e) => onChange({ ...day, enabled: e.target.checked })} />
          {" "}{name}
        </label>
        <span className="times">{describe(day)}</span>
      </div>
      <div className="range">
        <div className="track">
          <div className="fill" style={{
            left: `${(day.start / DAY_MINUTES) * 100}%`,
            right: `${100 - (day.end / DAY_MINUTES) * 100}%`,
          }} />
        </div>
        <input {...slider} value={day.start} aria-label={`${name} wake time`} aria-valuetext={formatTime(day.start)}
          onChange={(e) => onChange({ ...day, start: Math.min(Number(e.target.value), day.end - MIN_AWAKE) })} />
        <input {...slider} value={day.end} aria-label={`${name} bedtime`} aria-valuetext={formatTime(day.end)}
          onChange={(e) => onChange({ ...day, end: Math.max(Number(e.target.value), day.start + MIN_AWAKE) })} />
      </div>
      <div className="ticks"><span>12 AM</span><span>6 AM</span><span>Noon</span><span>6 PM</span><span>12 AM</span></div>
    </div>
  );
}

export default function WakeHours() {
  const [days, setDays] = useState<WakeDay[]>([]);
  const [busy, setBusy] = useState(true);
  const [message, showMessage] = useMessage("Loading...");

  useEffect(() => {
    request<{ wake: WakeDay[] }>("/api/settings").then(({ wake }) => {
      setDays(wake);
      setBusy(false);
      showMessage("");
    }).catch((err) => showMessage(`Couldn't load settings: ${errorText(err)}`, true));
  }, []);

  function change(index: number, day: WakeDay) {
    setDays(days.map((old, i) => (i === index ? day : old)));
    showMessage("Unsaved changes");
  }

  async function save(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    showMessage("Saving...");
    try {
      await request("/api/settings", "PUT", { wake: days });
      showMessage("Saved");
    } catch (err) {
      showMessage(`Couldn't save: ${errorText(err)}`, true);
    }
    setBusy(false);
  }

  return (
    <form className="card" onSubmit={save}>
      <h3>Wake hours</h3>
      <p className="sub">The picture only changes during these hours. Uncheck a day to keep the same picture all day.</p>
      {days.map((day, i) => <Day key={DAYS[i]} name={DAYS[i]} day={day} onChange={(changed) => change(i, changed)} />)}
      <div className="actions">
        <button type="submit" disabled={busy}>Save</button>
        <Message {...message} />
      </div>
    </form>
  );
}
