"use client";

import { FormEvent, useState } from "react";
import { Message, sendChat, visible } from "./chat";

export default function ChatPage() {
  const [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    const text = draft.trim();
    if (!text || pending) return;
    const history: Message[] = [...messages, { role: "user", content: text }];
    setMessages(history);
    setDraft("");
    setPending(true);
    setError(null);
    try {
      setMessages([...history, ...(await sendChat(history))]);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setPending(false);
    }
  }

  return (
    <main className="mx-auto flex h-screen max-w-3xl flex-col p-4">
      <h1 className="mb-4 text-xl font-semibold">Gopher Path</h1>
      <div className="flex-1 space-y-3 overflow-y-auto">
        {visible(messages).map((m, i) => (
          <div
            key={i}
            className={`whitespace-pre-wrap rounded-lg px-3 py-2 ${
              m.role === "user" ? "ml-auto max-w-[80%] bg-[#7a0019] text-white" : "max-w-[90%] bg-white shadow-sm"
            }`}
          >
            {m.content}
          </div>
        ))}
        {pending && <p className="text-sm text-neutral-500">Checking the catalog…</p>}
        {error && <p className="text-sm text-red-700">{error}</p>}
      </div>
      <form onSubmit={submit} className="mt-4 flex gap-2">
        <input
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder="What should I take after CSCI 2041?"
          className="flex-1 rounded-lg border border-neutral-300 px-3 py-2"
        />
        <button
          type="submit"
          disabled={pending || !draft.trim()}
          className="rounded-lg bg-[#7a0019] px-4 py-2 text-white disabled:opacity-50"
        >
          Send
        </button>
      </form>
      <p className="mt-2 text-xs text-neutral-500">
        Not affiliated with the University of Minnesota. Confirm plans with your advisor.
      </p>
    </main>
  );
}
