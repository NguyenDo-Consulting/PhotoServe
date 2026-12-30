import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";
import { Link } from "react-router";
import { errorText, request, type Status } from "../api";

const REFRESH_MS = 15000;
const PREPARING_REFRESH_MS = 1000;

type Section = "current" | "next";

function nextMessage(status: Status): string {
  if (status.preparing) return "Getting another photo...";
  if (status.next_error) return status.next_error;
  if (status.show_next) return "Will show the next time the frame checks in, usually within a minute or two.";
  return "Will show at the next scheduled change.";
}

interface PhotoProps {
  id: string;
  path: string;
  alt: string;
  liked: boolean;
  canLike: boolean;
  onLike: () => void;
  loading?: boolean;
  children?: ReactNode;
}

function Photo({ id, path, alt, liked, canLike, onLike, loading, children }: PhotoProps) {
  const query = `?id=${encodeURIComponent(id)}`;
  return (
    <div className={loading ? "loading" : undefined}>
      <div className="pic">
        <a href={`/original${query}`} target="_blank" title="Open the full-resolution original">
          <img src={`/preview.jpg${query}`} alt={alt} />
        </a>
        <button type="button" className="like" aria-label="Like" aria-pressed={liked}
          title={liked ? "Unlike" : "Like"} disabled={!canLike} onClick={onLike}>
          <svg viewBox="0 0 24 24" aria-hidden="true">
            <path d="M12 20.5 4.2 12.9a5 5 0 0 1 7.1-7.1l.7.7.7-.7a5 5 0 0 1 7.1 7.1z" />
          </svg>
        </button>
      </div>
      <div className="path">{path}</div>
      {children}
    </div>
  );
}

export default function Dashboard() {
  const [status, setStatus] = useState<Status>();
  const [offline, setOffline] = useState(false);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<{ section: Section; text: string }>();
  const timer = useRef<number>(undefined);
  const mounted = useRef(false);

  const refresh = useCallback(async () => {
    clearTimeout(timer.current);
    let delay = REFRESH_MS;
    try {
      const latest = await request<Status>("/api/status");
      if (latest.preparing) delay = PREPARING_REFRESH_MS;
      setStatus(latest);
      setOffline(false);
    } catch (err) {
      console.error(err);
      setOffline(true);
    }
    setProblem(undefined);
    clearTimeout(timer.current);
    if (mounted.current) timer.current = window.setTimeout(refresh, delay);
  }, []);

  useEffect(() => {
    mounted.current = true;
    refresh();
    // Phones pause apps in the background, so update as soon as this one is reopened.
    const onVisible = () => { if (!document.hidden) refresh(); };
    document.addEventListener("visibilitychange", onVisible);
    return () => {
      mounted.current = false;
      clearTimeout(timer.current);
      document.removeEventListener("visibilitychange", onVisible);
    };
  }, [refresh]);

  // Send an action, then show any problem under the photo it was about.
  async function act(section: Section, url: string, data = {}) {
    setBusy(true);
    let failed = "";
    try {
      await request(url, "POST", data);
    } catch (err) {
      failed = errorText(err);
    }
    await refresh();
    if (failed) setProblem({ section, text: failed });
    setBusy(false);
  }

  const problemFor = (section: Section) => (problem?.section === section ? problem.text : "");
  const nextError = problemFor("next") || (!status?.preparing && status?.next_error);

  return (
    <div className="wrap wide">
      <div className="top">
        <h2>ePaper Frame {status && `(${status.device_id})`}</h2>
        <Link to="/settings">Settings</Link>
      </div>
      {offline && <div className="error">Can't reach the PhotoServe server. Retrying...</div>}

      <div className="grid">
        <div className="card">
          <div className="lbl">Battery (Last Heartbeat)</div>
          <div className="val">{!status ? "—" : status.battery === null ? "Waiting for heartbeat..." : `${status.battery}%`}</div>
          <div className="sub">Wi-Fi: {status && status.wifi_rssi !== null ? `${status.wifi_rssi} dBm` : "—"}</div>
        </div>
        <div className="card">
          <div className="lbl">Last Image Changed</div>
          <div className="val">{status?.last_image_change ?? "—"}</div>
          {status?.sleeping_until && <div className="sub">Sleeping until {status.sleeping_until}</div>}
        </div>
        <div className="card">
          <div className="lbl">Last Heartbeat</div>
          <div className="val">{status?.last_heartbeat ?? "—"}</div>
        </div>
      </div>

      <div className="photos">
        <section className="box">
          <h3>On the frame</h3>
          {status?.image_id ? (
            <Photo id={status.image_id} path={status.original_path} alt="Photo on the frame"
              liked={status.image_liked} canLike={!busy}
              onLike={() => act("current", "/api/like", { id: status.image_id, liked: !status.image_liked })}>
              {status.location && (
                <div className="path location">
                  <a href={`https://www.google.com/maps/search/?api=1&query=${status.location.join("%2C")}`}
                    target="_blank" rel="noopener noreferrer" title="Open in Google Maps">
                    {status.place || status.location.join(", ")}
                  </a>
                </div>
              )}
            </Photo>
          ) : <div className="empty">Nothing sent since the server started</div>}
          <div className="sub bad" role="status">{problemFor("current")}</div>
        </section>

        <section className="box">
          <h3>Up next</h3>
          {status?.next_id ? (
            <Photo id={status.next_id} path={status.next_path} alt="Next photo" loading={status.preparing}
              liked={status.next_liked} canLike={!busy && !status.preparing}
              onLike={() => act("next", "/api/like", { id: status.next_id, liked: !status.next_liked })} />
          ) : <div className="empty">{!status || status.preparing ? "Preparing a photo..." : "No photo ready"}</div>}
          <div className="actions">
            <button type="button" className="secondary" disabled={!status || busy || status.preparing}
              onClick={() => act("next", "/api/next/another")}>Try another</button>
            <button type="button" disabled={!status?.next_id || busy || status.preparing}
              onClick={() => (status?.show_next
                ? act("next", "/api/next/cancel")
                : act("next", "/api/next/show", { id: status?.next_id }))}>
              {status?.show_next ? "Cancel" : "Show this one"}
            </button>
          </div>
          <div className={nextError ? "sub bad" : "sub"} role="status">
            {problemFor("next") || (status && nextMessage(status))}
          </div>
        </section>
      </div>
    </div>
  );
}
