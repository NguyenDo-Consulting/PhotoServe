type Method = "GET" | "POST" | "PUT";

/** Calls the PhotoServe API. Throws an Error with a message for the user if it fails. */
export async function request<T>(url: string, method: Method = "GET", data?: unknown): Promise<T> {
  const res = await fetch(url, method === "GET" ? undefined : {
    method,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data ?? {}),
  });
  const body = await res.json();
  if (!res.ok) throw new Error(body.error || `HTTP ${res.status}`);
  return body;
}

export function errorText(err: unknown): string {
  return err instanceof Error ? err.message : String(err);
}

export interface Status {
  device_id: string;
  battery: number | null;
  wifi_rssi: number | null;
  last_heartbeat: string;
  last_image_change: string;
  sleeping_until: string | null;
  image_id: string;
  original_path: string;
  image_liked: boolean;
  location: [number, number] | null;
  place: string | null;
  next_id: string;
  next_path: string;
  next_liked: boolean;
  next_error: string;
  preparing: boolean;
  show_next: boolean;
}

export interface Session {
  is_set: boolean; // A settings password has been created
  signed_in: boolean;
}

export interface WakeDay {
  enabled: boolean;
  start: number; // Minutes after midnight
  end: number;
}

export interface NasSettings {
  host: string;
  share: string;
  user: string;
  folders: string[];
  skip: string[]; // Names of folders and files to leave out
  has_password: boolean;
}
