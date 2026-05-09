"use client";

import { Button } from "@/components/Button";
import { Card } from "@/components/Card";
import { RunDetailsDrawer } from "@/components/RunDetails";
import { ScoreBadge, SlideQAPanel } from "@/components/SlideQAPanel";
import {
  DeckOutput,
  HookMode,
  ProfileSummary,
  QAReport,
  SlideScore,
  downloadUrl,
  generateDeck,
  listOutputs,
  listProfiles,
  thumbUrl,
} from "@/lib/api";
import { Download, FileText, Info } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

type LogEntry = { event: string; data: any; ts: number };

const STATUS_BADGE: Record<string, string> = {
  ok: "bg-emerald-500/10 text-emerald-600",
  repaired: "bg-amber-500/10 text-amber-600",
  failed: "bg-red-500/10 text-red-600",
};

export default function GeneratePage() {
  const [profiles, setProfiles] = useState<ProfileSummary[]>([]);
  const [outputs, setOutputs] = useState<DeckOutput[]>([]);
  const [topic, setTopic] = useState("");
  const [audience, setAudience] = useState("");
  const [slideCount, setSlideCount] = useState(12);
  const [profileName, setProfileName] = useState("default");
  const [outline, setOutline] = useState("");
  const [mode, setMode] = useState<HookMode>("advisory");
  const [busy, setBusy] = useState(false);
  const [log, setLog] = useState<LogEntry[]>([]);
  const [result, setResult] = useState<any | null>(null);
  const [drawerStem, setDrawerStem] = useState<string | null>(null);
  const [slidePanel, setSlidePanel] = useState<{
    slide: SlideScore;
    thumbnailName: string;
  } | null>(null);

  const refreshOutputs = useCallback(async () => {
    try {
      setOutputs(await listOutputs());
    } catch {
      /* ignore */
    }
  }, []);

  useEffect(() => {
    (async () => {
      try {
        const p = await listProfiles();
        setProfiles(p);
        if (p.length && !p.find((x) => x.name === profileName)) {
          setProfileName(p[0].name);
        }
      } catch {
        /* ignore */
      }
      refreshOutputs();
    })();
  }, [refreshOutputs]);

  const onSubmit = useCallback(async () => {
    if (!topic.trim()) return;
    setBusy(true);
    setLog([]);
    setResult(null);
    try {
      for await (const ev of generateDeck({
        topic,
        audience: audience || undefined,
        slide_count: slideCount,
        profile_name: profileName,
        outline: outline || undefined,
        mode,
      })) {
        setLog((l) => [...l, { ...ev, ts: Date.now() }]);
        if (ev.event === "done") {
          setResult(ev.data);
          await refreshOutputs();
        }
      }
    } catch (e: any) {
      setLog((l) => [
        ...l,
        { event: "error", data: { message: e.message }, ts: Date.now() },
      ]);
    } finally {
      setBusy(false);
    }
  }, [topic, audience, slideCount, profileName, outline, mode, refreshOutputs]);

  return (
    <div className="space-y-8">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight">Generate</h1>
        <p className="mt-1 text-sm text-muted">
          Produce a deck that matches your selected style profile and obeys
          your style guide.
        </p>
      </header>

      <Card className="space-y-4">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Field label="Topic *">
            <input
              className="input"
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
              placeholder="Acme Q2 investor update"
              disabled={busy}
            />
          </Field>
          <Field label="Audience">
            <input
              className="input"
              value={audience}
              onChange={(e) => setAudience(e.target.value)}
              placeholder="board, customer, sales team..."
              disabled={busy}
            />
          </Field>
          <Field label="Slide count">
            <input
              type="number"
              min={3}
              max={40}
              className="input"
              value={slideCount}
              onChange={(e) => setSlideCount(parseInt(e.target.value) || 12)}
              disabled={busy}
            />
          </Field>
          <Field label="Profile">
            <select
              className="input"
              value={profileName}
              onChange={(e) => setProfileName(e.target.value)}
              disabled={busy || profiles.length === 0}
            >
              {profiles.length === 0 ? (
                <option value="">No profiles — build one first</option>
              ) : (
                profiles.map((p) => (
                  <option key={p.name} value={p.name}>
                    {p.name}
                  </option>
                ))
              )}
            </select>
          </Field>
        </div>

        <Field label="Outline (optional)">
          <textarea
            className="input min-h-32 font-mono text-xs"
            value={outline}
            onChange={(e) => setOutline(e.target.value)}
            placeholder={"e.g.\\n1. Where we are\\n2. What changed\\n3. Ask"}
            disabled={busy}
          />
        </Field>

        <div className="flex flex-wrap items-center justify-between gap-3 pt-2">
          <div className="flex items-center gap-3">
            <span className="text-xs uppercase tracking-wide text-muted">
              Enforcement
            </span>
            <div className="inline-flex rounded-md border p-0.5 text-xs">
              {(["advisory", "strict"] as const).map((m) => (
                <button
                  key={m}
                  type="button"
                  onClick={() => setMode(m)}
                  disabled={busy}
                  className={
                    "rounded px-3 py-1 transition " +
                    (mode === m
                      ? "bg-fg text-bg"
                      : "text-muted hover:text-fg")
                  }
                >
                  {m}
                </button>
              ))}
            </div>
            <span
              className="inline-flex items-center gap-1 text-xs text-muted"
              title={
                mode === "advisory"
                  ? "Hooks auto-repair the plan and log violations."
                  : "Hooks deny offending plans; the LLM retries up to 3 times."
              }
            >
              <Info className="h-3 w-3" />
              {mode === "advisory" ? "auto-repair" : "deny + retry"}
            </span>
          </div>
          <Button
            onClick={onSubmit}
            disabled={busy || !topic.trim() || profiles.length === 0}
          >
            {busy ? "Generating..." : "Generate deck"}
          </Button>
        </div>
      </Card>

      {(busy || log.length > 0) && (
        <section>
          <h2 className="mb-2 text-sm uppercase tracking-wide text-muted">
            Progress
          </h2>
          <Card className="font-mono text-xs">
            {log.length === 0 ? (
              <span className="text-muted">Starting...</span>
            ) : (
              log.map((entry, i) => (
                <div key={i} className="leading-relaxed">
                  <span className="text-muted">[{entry.event}]</span>{" "}
                  {typeof entry.data === "string"
                    ? entry.data
                    : JSON.stringify(entry.data)}
                </div>
              ))
            )}
          </Card>
        </section>
      )}

      {result?.filename && (
        <section className="space-y-3">
          <h2 className="text-lg font-medium">Your deck is ready</h2>
          <Card className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3">
              <FileText className="h-5 w-5 text-muted" />
              <div>
                <div className="font-medium">{result.filename}</div>
                <div className="flex items-center gap-2 text-xs text-muted">
                  {result.run_status && (
                    <span
                      className={
                        "rounded px-1.5 py-0.5 " +
                        (STATUS_BADGE[result.run_status] || "")
                      }
                    >
                      {result.run_status}
                    </span>
                  )}
                  {result.violations > 0 && (
                    <span>
                      {result.violations} violation
                      {result.violations === 1 ? "" : "s"}
                    </span>
                  )}
                  {result.retries > 0 && (
                    <span>· {result.retries} retr{result.retries === 1 ? "y" : "ies"}</span>
                  )}
                </div>
              </div>
            </div>
            <div className="flex items-center gap-2">
              <Button
                variant="secondary"
                onClick={() => setDrawerStem(result.stem)}
              >
                Run details
              </Button>
              <a
                href={downloadUrl(result.filename)}
                className="inline-flex h-9 items-center gap-2 rounded-md bg-fg px-4 text-sm font-medium text-bg"
                download
              >
                <Download className="h-4 w-4" />
                Download
              </a>
            </div>
          </Card>
          {result.qa && (
            <Card className="space-y-2">
              <div className="flex items-center gap-3">
                <ScoreBadge
                  score={result.qa.aggregate_score}
                  threshold={result.qa.threshold}
                  className="h-8 min-w-[3rem] text-sm"
                />
                <div className="text-sm">
                  <div className="font-medium">QA score</div>
                  {result.qa.summary && (
                    <div className="text-xs text-muted">
                      {result.qa.summary}
                    </div>
                  )}
                </div>
              </div>
            </Card>
          )}

          {result.thumbnails?.length > 0 && (
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
              {result.thumbnails.map((name: string, i: number) => {
                const slideScore: SlideScore | undefined =
                  result.qa?.slides?.find(
                    (s: SlideScore) => s.index === i
                  );
                const isFailing =
                  result.qa &&
                  slideScore &&
                  slideScore.score < result.qa.threshold;
                return (
                  <button
                    key={name}
                    onClick={() => {
                      if (slideScore) {
                        setSlidePanel({ slide: slideScore, thumbnailName: name });
                      }
                    }}
                    className={
                      "group relative block overflow-hidden rounded-md border text-left transition " +
                      (slideScore ? "hover:border-fg/40" : "cursor-default")
                    }
                  >
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img
                      src={thumbUrl(result.stem, name)}
                      alt={name}
                      className="block w-full"
                    />
                    {slideScore && (
                      <div className="absolute right-1.5 top-1.5">
                        <ScoreBadge
                          score={slideScore.score}
                          threshold={result.qa.threshold}
                          className={isFailing ? "ring-2 ring-red-500/30" : ""}
                        />
                      </div>
                    )}
                  </button>
                );
              })}
            </div>
          )}
        </section>
      )}

      <section className="space-y-3">
        <h2 className="text-lg font-medium">
          Past generations{" "}
          <span className="text-sm font-normal text-muted">
            ({outputs.length})
          </span>
        </h2>
        {outputs.length === 0 ? (
          <Card className="text-sm text-muted">No decks yet.</Card>
        ) : (
          <ul className="divide-y rounded-xl border">
            {outputs.map((o) => (
              <li
                key={o.filename}
                className="flex items-center justify-between px-4 py-2.5 text-sm"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <span className="truncate font-medium">{o.filename}</span>
                    {o.run_status && (
                      <span
                        className={
                          "shrink-0 rounded px-1.5 py-0.5 text-[10px] " +
                          (STATUS_BADGE[o.run_status] || "")
                        }
                      >
                        {o.run_status}
                      </span>
                    )}
                  </div>
                  <div className="text-xs text-muted">
                    {(o.size_bytes / 1024).toFixed(0)} KB ·{" "}
                    {new Date(o.created_at).toLocaleString()}
                    {(o.violations || 0) > 0 && (
                      <>
                        {" · "}
                        {o.violations} violation{o.violations === 1 ? "" : "s"}
                      </>
                    )}
                  </div>
                </div>
                <div className="flex items-center gap-3">
                  <button
                    onClick={() => setDrawerStem(o.stem)}
                    className="text-xs text-muted hover:text-fg"
                  >
                    details
                  </button>
                  <a
                    href={downloadUrl(o.filename)}
                    className="text-muted hover:text-fg"
                    download
                    aria-label={`Download ${o.filename}`}
                  >
                    <Download className="h-4 w-4" />
                  </a>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      {drawerStem && (
        <RunDetailsDrawer
          stem={drawerStem}
          onClose={() => setDrawerStem(null)}
        />
      )}

      {slidePanel && result?.stem && result?.qa && (
        <SlideQAPanel
          stem={result.stem}
          slide={slidePanel.slide}
          thumbnailName={slidePanel.thumbnailName}
          threshold={result.qa.threshold}
          onClose={() => setSlidePanel(null)}
          onRegenerated={(qa: QAReport | null, thumbnails: string[]) => {
            setResult((r: any) => ({
              ...r,
              qa: qa || r.qa,
              thumbnails: thumbnails.length ? thumbnails : r.thumbnails,
            }));
            refreshOutputs();
          }}
        />
      )}
    </div>
  );
}

function Field({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <label className="block">
      <span className="mb-1 block text-xs uppercase tracking-wide text-muted">
        {label}
      </span>
      {children}
    </label>
  );
}
