"use client";

import { Button } from "@/components/Button";
import { Card } from "@/components/Card";
import { useEffect, useRef, useState } from "react";

const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export default function StyleGuidePage() {
  const [content, setContent] = useState("");
  const [original, setOriginal] = useState("");
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState<string | null>(null);
  const taRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    (async () => {
      const r = await fetch(`${API}/style-guide`, { cache: "no-store" });
      const j = await r.json();
      setContent(j.content || "");
      setOriginal(j.content || "");
    })();
  }, []);

  const dirty = content !== original;

  const onSave = async () => {
    setBusy(true);
    setStatus(null);
    try {
      const r = await fetch(`${API}/style-guide`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ content }),
      });
      if (!r.ok) throw new Error(await r.text());
      const j = await r.json();
      setOriginal(j.content);
      setStatus("Saved.");
    } catch (e: any) {
      setStatus(`Save failed: ${e.message}`);
    } finally {
      setBusy(false);
    }
  };

  const onRevert = () => {
    setContent(original);
    setStatus(null);
  };

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight">Style guide</h1>
        <p className="mt-1 text-sm text-muted">
          Free-form rules the generator must obey on every run. Saved to{" "}
          <code className="font-mono text-xs">style-guide.md</code> at the repo
          root.
        </p>
      </header>

      <Card className="space-y-3">
        <div className="flex items-center justify-between">
          <div className="text-xs text-muted">
            {dirty ? "Unsaved changes" : "In sync with disk"}
          </div>
          <div className="flex gap-2">
            <Button variant="secondary" onClick={onRevert} disabled={!dirty || busy}>
              Revert
            </Button>
            <Button onClick={onSave} disabled={!dirty || busy}>
              {busy ? "Saving..." : "Save"}
            </Button>
          </div>
        </div>
        <textarea
          ref={taRef}
          value={content}
          onChange={(e) => setContent(e.target.value)}
          spellCheck={false}
          className="h-[60vh] w-full resize-none rounded-md border bg-bg p-4 font-mono text-sm leading-relaxed outline-none focus:border-fg/40"
          placeholder="# Style guide&#10;&#10;Add free-form rules here. They override anything inferred from the corpus."
        />
        {status && <div className="text-xs text-muted">{status}</div>}
      </Card>
    </div>
  );
}
