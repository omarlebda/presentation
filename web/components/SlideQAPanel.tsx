"use client";

import { Button } from "@/components/Button";
import { QAReport, SlideScore, regenerateSlide, thumbUrl } from "@/lib/api";
import { RefreshCw, X } from "lucide-react";
import { useState } from "react";

export function scoreColor(score: number, threshold = 80): string {
  if (score >= threshold) return "bg-emerald-500";
  if (score >= threshold - 15) return "bg-amber-500";
  return "bg-red-500";
}

export function ScoreBadge({
  score,
  threshold = 80,
  className = "",
}: {
  score: number;
  threshold?: number;
  className?: string;
}) {
  return (
    <span
      className={
        "inline-flex h-6 min-w-[2.25rem] items-center justify-center rounded text-[11px] font-semibold text-white " +
        scoreColor(score, threshold) +
        " " +
        className
      }
    >
      {score}
    </span>
  );
}

export function SlideQAPanel({
  stem,
  slide,
  thumbnailName,
  threshold,
  onClose,
  onRegenerated,
}: {
  stem: string;
  slide: SlideScore;
  thumbnailName: string;
  threshold: number;
  onClose: () => void;
  onRegenerated: (qa: QAReport | null, thumbnails: string[]) => void;
}) {
  const [instruction, setInstruction] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const onRegen = async () => {
    setBusy(true);
    setError(null);
    try {
      const result = await regenerateSlide(stem, slide.index, instruction);
      onRegenerated(result.qa, result.thumbnails);
      onClose();
    } catch (e: any) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/30">
      <div
        className="absolute inset-0"
        onClick={onClose}
        aria-hidden="true"
      />
      <aside className="relative h-full w-full max-w-md overflow-y-auto border-l bg-bg p-6 shadow-2xl">
        <div className="mb-4 flex items-start justify-between">
          <div>
            <div className="text-xs uppercase tracking-wide text-muted">
              Slide {slide.index}
            </div>
            <div className="mt-1 flex items-center gap-2">
              <ScoreBadge score={slide.score} threshold={threshold} />
              <span className="text-sm text-muted">
                threshold {threshold}
              </span>
            </div>
          </div>
          <button
            onClick={onClose}
            className="text-muted hover:text-fg"
            aria-label="Close"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="mb-4 overflow-hidden rounded-md border">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img
            src={thumbUrl(stem, thumbnailName)}
            alt={`Slide ${slide.index}`}
            className="block w-full"
          />
        </div>

        {slide.issues.length > 0 && (
          <div className="mb-4">
            <div className="mb-1 text-xs uppercase tracking-wide text-muted">
              Issues
            </div>
            <ul className="list-disc space-y-1 pl-5 text-sm">
              {slide.issues.map((issue, i) => (
                <li key={i}>{issue}</li>
              ))}
            </ul>
          </div>
        )}

        {slide.suggestion && (
          <div className="mb-4">
            <div className="mb-1 text-xs uppercase tracking-wide text-muted">
              Suggestion
            </div>
            <p className="text-sm">{slide.suggestion}</p>
          </div>
        )}

        <div className="mb-4">
          <div className="mb-1 text-xs uppercase tracking-wide text-muted">
            Extra instruction (optional)
          </div>
          <textarea
            className="input min-h-24 font-sans"
            value={instruction}
            onChange={(e) => setInstruction(e.target.value)}
            placeholder="e.g. swap to a stat callout with the 128% NRR figure"
            disabled={busy}
          />
        </div>

        {error && (
          <div className="mb-3 rounded border border-red-500/30 bg-red-500/10 p-2 text-xs text-red-600">
            {error}
          </div>
        )}

        <Button onClick={onRegen} disabled={busy} className="w-full">
          <RefreshCw className={"h-4 w-4 " + (busy ? "animate-spin" : "")} />
          {busy ? "Regenerating..." : "Regenerate this slide"}
        </Button>
      </aside>
    </div>
  );
}
