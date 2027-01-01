"use client";

import { DragEvent, FormEvent, useEffect, useState } from "react";
import { CheckResult, checkPlan, loadPlan, moveCourse, sharePlan, tidyCode } from "./plan";

const TERMS = ["Fall", "Spring"];

export default function PlannerPage() {
  const [semesters, setSemesters] = useState<string[][]>([[], [], [], []]);
  const [completed, setCompleted] = useState("");
  const [result, setResult] = useState<CheckResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [shareUrl, setShareUrl] = useState<string | null>(null);

  useEffect(() => {
    const id = new URLSearchParams(window.location.search).get("id");
    if (!id) return;
    loadPlan(id)
      .then((plan) => {
        setSemesters(plan.semesters.length ? plan.semesters : [[]]);
        setCompleted(plan.completed.join(", "));
      })
      .catch((err) => setError(err instanceof Error ? err.message : String(err)));
  }, []);

  const taken = () => completed.split(",").map(tidyCode).filter(Boolean);

  useEffect(() => {
    setShareUrl(null);
  }, [semesters, completed]);

  async function share() {
    try {
      const id = await sharePlan({ semesters, completed: taken() });
      const url = `${window.location.origin}/plan?id=${id}`;
      window.history.replaceState(null, "", `/plan?id=${id}`);
      setShareUrl(url);
      await navigator.clipboard?.writeText(url).catch(() => undefined);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  useEffect(() => {
    const timer = setTimeout(() => {
      checkPlan(semesters, taken())
        .then((r) => {
          setResult(r);
          setError(null);
        })
        .catch((err) => setError(err instanceof Error ? err.message : String(err)));
    }, 300);
    return () => clearTimeout(timer);
  }, [semesters, completed]);

  function add(e: FormEvent<HTMLFormElement>, term: number) {
    e.preventDefault();
    const input = e.currentTarget.elements.namedItem("code") as HTMLInputElement;
    const code = tidyCode(input.value);
    if (!code || semesters.some((s) => s.includes(code))) return;
    setSemesters(semesters.map((s, i) => (i === term ? [...s, code] : s)));
    input.value = "";
  }

  function remove(term: number, index: number) {
    setSemesters(semesters.map((s, i) => (i === term ? s.filter((_, j) => j !== index) : s)));
  }

  function drop(e: DragEvent, to: number) {
    e.preventDefault();
    const [from, index] = e.dataTransfer.getData("text/plain").split(":").map(Number);
    setSemesters(moveCourse(semesters, from, index, to));
  }

  const problemsFor = (term: number, code: string) =>
    result?.problems.filter((p) => p.semester === term + 1 && p.course === code) ?? [];

  return (
    <main className="mx-auto max-w-6xl p-4">
      <h1 className="mb-4 text-xl font-semibold">Semester planner</h1>
      <label className="mb-4 block text-sm">
        Already taken (comma-separated)
        <input
          value={completed}
          onChange={(e) => setCompleted(e.target.value)}
          placeholder="CSCI 1133, MATH 1271"
          className="mt-1 w-full rounded-lg border border-neutral-300 px-3 py-2"
        />
      </label>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {semesters.map((term, t) => (
          <section
            key={t}
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => drop(e, t)}
            className="min-h-48 rounded-lg bg-white p-3 shadow-sm"
          >
            <h2 className="mb-2 text-sm font-medium">
              {TERMS[t % 2]} · year {Math.floor(t / 2) + 1}
            </h2>
            <ul className="space-y-2">
              {term.map((code, i) => {
                const problems = problemsFor(t, code);
                return (
                  <li
                    key={code}
                    draggable
                    onDragStart={(e) => e.dataTransfer.setData("text/plain", `${t}:${i}`)}
                    className={`cursor-grab rounded border px-2 py-1 text-sm ${
                      problems.length ? "border-red-400 bg-red-50" : "border-neutral-200"
                    }`}
                  >
                    <div className="flex justify-between">
                      <span>{code}</span>
                      <button onClick={() => remove(t, i)} className="text-neutral-400" aria-label={`remove ${code}`}>
                        ×
                      </button>
                    </div>
                    {problems.map((p, k) => (
                      <p key={k} className="text-xs text-red-700">
                        needs one of {p.missing_one_of.join(", ")} first
                        {p.catalog_url && (
                          <>
                            {" · "}
                            <a href={p.catalog_url} target="_blank" rel="noreferrer" className="underline">
                              catalog
                            </a>
                          </>
                        )}
                      </p>
                    ))}
                  </li>
                );
              })}
            </ul>
            <form onSubmit={(e) => add(e, t)} className="mt-2">
              <input name="code" placeholder="Add course" className="w-full rounded border border-neutral-300 px-2 py-1 text-sm" />
            </form>
          </section>
        ))}
      </div>
      <div className="mt-3 flex gap-2">
        <button
          onClick={() => setSemesters([...semesters, []])}
          className="rounded-lg border border-neutral-300 px-3 py-1 text-sm"
        >
          Add semester
        </button>
        <button
          onClick={share}
          disabled={!semesters.some((s) => s.length)}
          className="rounded-lg border border-neutral-300 px-3 py-1 text-sm disabled:opacity-50"
        >
          Share plan
        </button>
      </div>
      {shareUrl && (
        <p className="mt-3 text-sm">
          Link copied:{" "}
          <a href={shareUrl} className="underline">
            {shareUrl}
          </a>
        </p>
      )}
      {error && <p className="mt-3 text-sm text-red-700">{error}</p>}
      {result?.ok && semesters.some((s) => s.length) && (
        <p className="mt-3 text-sm text-green-700">Every prereq is met by an earlier semester.</p>
      )}
    </main>
  );
}
