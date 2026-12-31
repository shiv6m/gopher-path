export type Message = {
  role: "user" | "assistant" | "tool";
  content: string | null;
  [key: string]: unknown;
};

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

/** Send the whole conversation, tool turns included, and get back the new
 * messages to append. */
export async function sendChat(messages: Message[]): Promise<Message[]> {
  const resp = await fetch(`${API_URL}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ messages }),
  });
  if (!resp.ok) {
    const body = await resp.json().catch(() => null);
    throw new Error(body?.detail ?? `chat failed (${resp.status})`);
  }
  return (await resp.json()).messages;
}

/** Only user turns and assistant answers are shown; tool calls stay hidden. */
export function visible(messages: Message[]): Message[] {
  return messages.filter((m) => (m.role === "user" || m.role === "assistant") && m.content);
}
