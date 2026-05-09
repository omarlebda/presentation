"use client";

import { Button } from "@/components/Button";
import { Card } from "@/components/Card";
import {
  DeckInfo,
  ProfileSummary,
  deleteDeck,
  deleteProfile,
  getProfile,
  ingestProfile,
  listDecks,
  listProfiles,
  uploadDeck,
} from "@/lib/api";
import { Trash2, UploadCloud } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";

type LogEntry = { event: string; data: any; ts: number };

export default function KnowledgeBasePage() {
  const [decks, setDecks] = useState<DeckInfo[]>([]);
  const [profiles, setProfiles] = useState<ProfileSummary[]>([]);
  const [profileDetail, setProfileDetail] = useState<any | null>(null);
  const [profileName, setProfileName] = useState("default");
  const [busy, setBusy] = useState(false);
  const [log, setLog] = useState<LogEntry[]>([]);
  const [dragOver, setDragOver] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  const refresh = useCallback(async () => {
    const [d, p] = await Promise.all([listDecks(), listProfiles()]);
    setDecks(d);
    setProfiles(p);
  }, []);

  useEffect(() => {
    refresh().catch(console.error);
  }, [refresh]);

  const handleFiles = useCallback(
    async (files: FileList | File[]) => {
      setBusy(true);
      try {
        for (const f of Array.from(files)) {
          if (!f.name.toLowerCase().endsWith(".pptx")) continue;
          await uploadDeck(f);
        }
        await refresh();
      } finally {
        setBusy(false);
      }
    },
    [refresh]
  );

  const onDrop = useCallback(
    (e: React.DragEvent) => {
      e.preventDefault();
      setDragOver(false);
      if (e.dataTransfer.files?.length) handleFiles(e.dataTransfer.files);
    },
    [handleFiles]
  );

  const detailRef = useRef<HTMLDivElement>(null);

  const onIngest = useCallback(async () => {
    setBusy(true);
    setLog([]);
    try {
      for await (const ev of ingestProfile(profileName)) {
        setLog((l) => [...l, { ...ev, ts: Date.now() }]);
        if (ev.event === "done" || ev.event === "error") {
          await refresh();
          if (ev.event === "done") {
            const detail = await getProfile(profileName);
            setProfileDetail(detail);
            // Scroll the new profile into view so the user sees it
            setTimeout(() => {
              detailRef.current?.scrollIntoView({
                behavior: "smooth",
                block: "start",
              });
            }, 100);
          }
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
  }, [profileName, refresh]);

  const onSelectProfile = useCallback(async (name: string) => {
    const detail = await getProfile(name);
    setProfileDetail(detail);
    setProfileName(name);
  }, []);

  return (
    <div className="space-y-8">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight">Knowledge base</h1>
        <p className="mt-1 text-sm text-muted">
          Upload your past decks. Build a style profile that future generations
          will follow.
        </p>
      </header>

      {/* Upload zone */}
      <Card
        onDragOver={(e) => {
          e.preventDefault();
          setDragOver(true);
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={onDrop}
        className={
          "border-dashed text-center transition " +
          (dragOver ? "border-fg/50 bg-fg/5" : "")
        }
      >
        <div className="flex flex-col items-center gap-2 py-8">
          <UploadCloud className="h-8 w-8 text-muted" />
          <div className="text-sm text-muted">
            Drag .pptx files here, or
          </div>
          <input
            ref={fileRef}
            type="file"
            accept=".pptx"
            multiple
            className="hidden"
            onChange={(e) => e.target.files && handleFiles(e.target.files)}
          />
          <Button
            variant="secondary"
            onClick={() => fileRef.current?.click()}
            disabled={busy}
          >
            Choose files
          </Button>
        </div>
      </Card>

      {/* Deck list */}
      <section className="space-y-3">
        <div className="flex items-baseline justify-between">
          <h2 className="text-lg font-medium">
            Decks{" "}
            <span className="text-sm font-normal text-muted">
              ({decks.length})
            </span>
          </h2>
        </div>
        {decks.length === 0 ? (
          <Card className="text-sm text-muted">No decks uploaded yet.</Card>
        ) : (
          <ul className="divide-y rounded-xl border">
            {decks.map((d) => (
              <li
                key={d.filename}
                className="flex items-center justify-between px-4 py-2.5 text-sm"
              >
                <span className="truncate">{d.filename}</span>
                <div className="flex items-center gap-3">
                  <span className="text-muted">
                    {(d.size_bytes / 1024 / 1024).toFixed(1)} MB
                  </span>
                  <button
                    onClick={async () => {
                      await deleteDeck(d.filename);
                      refresh();
                    }}
                    className="text-muted hover:text-red-600"
                    aria-label={`Delete ${d.filename}`}
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      {/* Build profile */}
      <section className="space-y-3">
        <h2 className="text-lg font-medium">Build profile</h2>
        <Card className="space-y-4">
          <div className="flex flex-wrap items-center gap-3">
            <label className="text-sm text-muted" htmlFor="profile-name">
              Name
            </label>
            <input
              id="profile-name"
              className="h-9 flex-1 min-w-48 rounded-md border bg-transparent px-3 text-sm outline-none focus:border-fg/40"
              value={profileName}
              onChange={(e) => setProfileName(e.target.value)}
              disabled={busy}
            />
            <Button onClick={onIngest} disabled={busy || decks.length === 0}>
              {busy ? "Building..." : "Build profile"}
            </Button>
          </div>

          {log.length > 0 && (
            <div className="rounded-md bg-fg/5 p-3 font-mono text-xs">
              {log.map((entry, i) => (
                <div key={i} className="leading-relaxed">
                  <span className="text-muted">
                    [{entry.event}]
                  </span>{" "}
                  {typeof entry.data === "string"
                    ? entry.data
                    : JSON.stringify(entry.data)}
                </div>
              ))}
            </div>
          )}
        </Card>
      </section>

      {/* Profiles */}
      <section className="space-y-3">
        <h2 className="text-lg font-medium">
          Profiles{" "}
          <span className="text-sm font-normal text-muted">
            ({profiles.length})
          </span>
        </h2>
        {profiles.length === 0 ? (
          <Card className="text-sm text-muted">No profiles yet.</Card>
        ) : (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            {profiles.map((p) => (
              <Card
                key={p.name}
                className="cursor-pointer transition hover:border-fg/30"
                onClick={() => onSelectProfile(p.name)}
              >
                <div className="flex items-center justify-between">
                  <div>
                    <div className="font-medium">{p.name}</div>
                    <div className="text-xs text-muted">
                      {p.decks} deck{p.decks === 1 ? "" : "s"}
                      {p.created_at &&
                        ` • ${new Date(p.created_at).toLocaleDateString()}`}
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    {p.primary && (
                      <span
                        title={p.primary}
                        className="inline-block h-5 w-5 rounded-full border"
                        style={{ background: p.primary }}
                      />
                    )}
                    <button
                      onClick={async (e) => {
                        e.stopPropagation();
                        await deleteProfile(p.name);
                        refresh();
                        if (profileDetail?.name === p.name)
                          setProfileDetail(null);
                      }}
                      className="text-muted hover:text-red-600"
                      aria-label={`Delete ${p.name}`}
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                </div>
              </Card>
            ))}
          </div>
        )}
      </section>

      {/* Profile detail */}
      {profileDetail && (
        <section ref={detailRef} className="space-y-3 scroll-mt-6">
          <h2 className="text-lg font-medium">
            Profile detail —{" "}
            <span className="font-mono text-base">{profileDetail.name}</span>
          </h2>
          <Card className="space-y-5">
            {/* Palette */}
            <div>
              <div className="text-xs uppercase tracking-wide text-muted">
                Palette
              </div>
              <div className="mt-2 flex flex-wrap gap-2">
                {(profileDetail.palette?.full || []).map((c: string) => (
                  <div key={c} className="flex items-center gap-2 text-xs">
                    <span
                      className="inline-block h-6 w-6 rounded border"
                      style={{ background: c }}
                    />
                    <span className="font-mono">{c}</span>
                  </div>
                ))}
              </div>
            </div>

            {/* Fonts */}
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
              {(["title", "body", "caption"] as const).map((role) => {
                const f = profileDetail.fonts?.[role];
                if (!f) return null;
                return (
                  <div key={role}>
                    <div className="text-xs uppercase tracking-wide text-muted">
                      {role}
                    </div>
                    <div className="mt-1 text-sm">
                      <span style={{ fontFamily: f.family }}>{f.family}</span>{" "}
                      <span className="text-muted">
                        · {f.weight} · {f.size_pt}pt
                      </span>
                    </div>
                  </div>
                );
              })}
            </div>

            {/* Layouts */}
            <div>
              <div className="text-xs uppercase tracking-wide text-muted">
                Layouts
              </div>
              <div className="mt-2 space-y-1.5">
                {(profileDetail.layouts || []).map((l: any) => (
                  <div key={l.id} className="flex items-center gap-3">
                    <span className="w-32 font-mono text-xs">{l.id}</span>
                    <div className="h-2 flex-1 rounded bg-fg/10">
                      <div
                        className="h-full rounded bg-fg/40"
                        style={{ width: `${(l.frequency * 100).toFixed(0)}%` }}
                      />
                    </div>
                    <span className="w-12 text-right text-xs text-muted">
                      {(l.frequency * 100).toFixed(0)}%
                    </span>
                  </div>
                ))}
              </div>
            </div>

            {/* Rhythm */}
            {profileDetail.rhythm?.length > 0 && (
              <div>
                <div className="text-xs uppercase tracking-wide text-muted">
                  Rhythm
                </div>
                <div className="mt-1 font-mono text-xs">
                  {profileDetail.rhythm.join(" → ")}
                </div>
              </div>
            )}

            {/* Notes */}
            {profileDetail.notes && (
              <div>
                <div className="text-xs uppercase tracking-wide text-muted">
                  Notes
                </div>
                <p className="mt-1 text-sm">{profileDetail.notes}</p>
              </div>
            )}
          </Card>
        </section>
      )}
    </div>
  );
}
