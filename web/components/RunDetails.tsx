"use client";

import { Button } from "@/components/Button";
import { Card } from "@/components/Card";
import { ScoreBadge } from "@/components/SlideQAPanel";
import {
  RunLog,
  Violation,
  ViolationSeverity,
  getRun,
} from "@/lib/api";
import { AlertTriangle, CheckCircle2, Info, X, XCircle } from "lucide-react";
import { useEffect, useState } from "react";

const SEVERITY_ICON: Record<
  ViolationSeverity,
  React.ComponentType<{ className?: string }>
> = {
  info: Info,
  warning: AlertTriangle,
  error: XCircle,
};

const SEVERITY_TINT: Record<ViolationSeverity, string> = {
  info: "text-blue-500",
  warning: "text-amber-500",
  error: "text-red-500",
};

const STATUS_BADGE: Record<RunLog["final_status"], string> = {
  ok: "bg-emerald-500/10 text-emerald-600",
  repaired: "bg-amber-500/10 text-amber-600",
  failed: "bg-red-500/10 text-red-600",
};

export function RunDetailsDrawer({
  stem,
  onClose,
}: {
  stem: string;
  onClose: () => void;
}) {
  const [run, setRun] = useState<RunLog | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const r = await getRun(stem);
        if (!cancelled) setRun(r);
      } catch (e: any) {
        if (!cancelled) setError(e.message);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [stem]);

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/30">
      <div
        className="absolute inset-0"
        onClick={onClose}
        aria-hidden="true"
      />
      <aside className="relative h-full w-full max-w-xl overflow-y-auto border-l bg-bg p-6 shadow-2xl">
        <div className="mb-4 flex items-start justify-between">
          <div>
            <div className="text-xs uppercase tracking-wide text-muted">
              Run details
            </div>
            <h2 className="font-mono text-lg font-medium">{stem}</h2>
          </div>
          <button
            onClick={onClose}
            className="text-muted hover:text-fg"
            aria-label="Close"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {error && (
          <Card className="border-red-500/30 text-sm text-red-600">
            {error}
          </Card>
        )}

        {run && (
          <div className="space-y-5">
            <Card className="space-y-2 text-sm">
              <RunStatRow label="Status">
                <span
                  className={
                    "rounded px-2 py-0.5 text-xs font-medium " +
                    STATUS_BADGE[run.final_status]
                  }
                >
                  {run.final_status}
                </span>
              </RunStatRow>
              <RunStatRow label="Mode">
                <code className="font-mono text-xs">{run.mode}</code>
              </RunStatRow>
              <RunStatRow label="Profile">
                <code className="font-mono text-xs">{run.profile}</code>
              </RunStatRow>
              <RunStatRow label="Retries">{run.retries}</RunStatRow>
              <RunStatRow label="Events">{run.events.length}</RunStatRow>
              <RunStatRow label="Started">
                {new Date(run.started_at).toLocaleString()}
              </RunStatRow>
              {run.error && (
                <RunStatRow label="Error">
                  <span className="text-red-500">{run.error}</span>
                </RunStatRow>
              )}
            </Card>

            <ViolationsList run={run} />

            {run.qa && (
              <div>
                <div className="mb-2 text-xs uppercase tracking-wide text-muted">
                  Visual QA
                </div>
                <Card className="space-y-2">
                  <div className="flex items-center gap-2">
                    <ScoreBadge
                      score={run.qa.aggregate_score}
                      threshold={run.qa.threshold}
                      className="h-7 min-w-[2.75rem] text-xs"
                    />
                    <div className="text-xs text-muted">
                      threshold {run.qa.threshold} · {run.qa.cycles} cycle
                      {run.qa.cycles === 1 ? "" : "s"}
                    </div>
                  </div>
                  {run.qa.summary && (
                    <div className="text-sm">{run.qa.summary}</div>
                  )}
                  {run.qa.slides.length > 0 && (
                    <ul className="grid grid-cols-2 gap-x-3 gap-y-1 pt-2 text-xs">
                      {run.qa.slides.map((s) => (
                        <li
                          key={s.index}
                          className="flex items-center justify-between"
                        >
                          <span className="text-muted">slide {s.index}</span>
                          <ScoreBadge
                            score={s.score}
                            threshold={run.qa!.threshold}
                            className="h-5 min-w-[2rem] text-[10px]"
                          />
                        </li>
                      ))}
                    </ul>
                  )}
                </Card>
              </div>
            )}

            <details className="rounded-md border bg-fg/5 p-3 text-xs">
              <summary className="cursor-pointer text-muted">
                Raw events ({run.events.length})
              </summary>
              <pre className="mt-2 max-h-72 overflow-auto whitespace-pre-wrap font-mono text-[11px] leading-relaxed">
                {JSON.stringify(run.events, null, 2)}
              </pre>
            </details>
          </div>
        )}

        {!run && !error && (
          <div className="text-sm text-muted">Loading...</div>
        )}
      </aside>
    </div>
  );
}

function RunStatRow({
  label,
  children,
}: {
  label: string;
  children: React.ReactNode;
}) {
  return (
    <div className="flex items-center justify-between">
      <span className="text-xs uppercase tracking-wide text-muted">
        {label}
      </span>
      <span>{children}</span>
    </div>
  );
}

function ViolationsList({ run }: { run: RunLog }) {
  const flat: Violation[] = run.events.flatMap((e) => e.violations);
  if (flat.length === 0) {
    return (
      <Card className="flex items-center gap-2 text-sm text-muted">
        <CheckCircle2 className="h-4 w-4 text-emerald-500" />
        Plan validated cleanly — no violations.
      </Card>
    );
  }

  return (
    <div>
      <div className="mb-2 text-xs uppercase tracking-wide text-muted">
        Violations ({flat.length})
      </div>
      <ul className="space-y-2">
        {flat.map((v, i) => {
          const Icon = SEVERITY_ICON[v.severity];
          return (
            <li
              key={i}
              className="rounded-md border bg-bg p-3 text-sm"
            >
              <div className="flex items-start gap-2">
                <Icon
                  className={"mt-0.5 h-4 w-4 shrink-0 " + SEVERITY_TINT[v.severity]}
                />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs">{v.code}</span>
                    {v.slide_index != null && (
                      <span className="text-xs text-muted">
                        slide {v.slide_index}
                      </span>
                    )}
                    {v.repaired && (
                      <span className="rounded bg-emerald-500/10 px-1.5 text-[10px] text-emerald-600">
                        repaired
                      </span>
                    )}
                  </div>
                  <div className="mt-0.5 text-sm">{v.message}</div>
                  {(v.before !== null || v.after !== null) && (
                    <div className="mt-1 font-mono text-[11px] text-muted">
                      {v.before !== null && v.before !== undefined && (
                        <span>before: {JSON.stringify(v.before)}</span>
                      )}
                      {v.after !== null && v.after !== undefined && (
                        <span className="ml-2">
                          after: {JSON.stringify(v.after)}
                        </span>
                      )}
                    </div>
                  )}
                </div>
              </div>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
