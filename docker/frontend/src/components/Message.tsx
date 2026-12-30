import { useState } from "react";

interface MessageState {
  text: string;
  isError: boolean;
}

/** The short status text next to a form's buttons. */
export function useMessage(initial = "") {
  const [message, setMessage] = useState<MessageState>({ text: initial, isError: false });
  const show = (text: string, isError = false) => setMessage({ text, isError });
  return [message, show] as const;
}

export function Message({ text, isError }: MessageState) {
  return <span role="status" className={isError ? "bad" : undefined}>{text}</span>;
}
