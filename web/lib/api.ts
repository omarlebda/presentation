const API = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export type DeckInfo = { filename: string; size_bytes: number };
export type ProfileSummary = {
  name: string;
  created_at?: string;
  decks: number;
  primary?: string;
};

export async function listDecks(): Promise<DeckInfo[]> {
  const r = await fetch(`${API}/knowledge-base`, { cache: "no-store" });
  if (!r.ok) throw new Error("Failed to list decks");
  return r.json();
}

export async function uploadDeck(file: File): Promise<DeckInfo> {
  const fd = new FormData();
  fd.append("file", file);
  const r = await fetch(`${API}/knowledge-base/upload`, {
    method: "POST",
    body: fd,
  });
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

export async function deleteDeck(filename: string): Promise<void> {
  const r = await fetch(
    `${API}/knowledge-base/${encodeURIComponent(filename)}`,
    { method: "DELETE" }
  );
  if (!r.ok) throw new Error("Failed to delete");
}

export async function listProfiles(): Promise<ProfileSummary[]> {
  const r = await fetch(`${API}/profiles`, { cache: "no-store" });
  if (!r.ok) throw new Error("Failed to list profiles");
  return r.json();
}

export async function getProfile(name: string): Promise<any> {
  const r = await fetch(`${API}/profiles/${encodeURIComponent(name)}`, {
    cache: "no-store",
  });
  if (!r.ok) throw new Error("Profile not found");
  return r.json();
}

export async function deleteProfile(name: string): Promise<void> {
  const r = await fetch(`${API}/profiles/${encodeURIComponent(name)}`, {
    method: "DELETE",
  });
  if (!r.ok) throw new Error("Failed to delete profile");
}

/**
 * Read an SSE response body manually. EventSource doesn't support POST, so
 * we drive the connection ourselves.
 */
async function* readSSE(
  response: Response
): AsyncGenerator<{ event: string; data: any }> {
  if (!response.ok || !response.body) throw new Error(await response.text());
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buf = "";

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });

    let idx;
    while ((idx = buf.indexOf("\n\n")) !== -1) {
      const chunk = buf.slice(0, idx);
      buf = buf.slice(idx + 2);

      let event = "message";
      const dataLines: string[] = [];
      for (const line of chunk.split("\n")) {
        if (line.startsWith("event:")) event = line.slice(6).trim();
        else if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
      }
      const dataStr = dataLines.join("\n");
      let data: any = dataStr;
      try {
        data = JSON.parse(dataStr);
      } catch {
        /* keep raw */
      }
      yield { event, data };
    }
  }
}

export async function* ingestProfile(
  name: string
): AsyncGenerator<{ event: string; data: any }> {
  const r = await fetch(`${API}/profiles`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify({ name }),
  });
  yield* readSSE(r);
}

export type HookMode = "advisory" | "strict";

export type GenerateRequest = {
  topic: string;
  audience?: string;
  slide_count?: number;
  profile_name?: string;
  outline?: string;
  output_name?: string;
  mode?: HookMode;
  max_retries?: number;
};

export async function* generateDeck(
  req: GenerateRequest
): AsyncGenerator<{ event: string; data: any }> {
  const r = await fetch(`${API}/generate`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify(req),
  });
  yield* readSSE(r);
}

export type DeckOutput = {
  filename: string;
  stem: string;
  size_bytes: number;
  created_at: string;
  run_status?: "ok" | "repaired" | "failed" | null;
  violations?: number;
  retries?: number;
};

export type ViolationSeverity = "info" | "warning" | "error";

export type Violation = {
  code: string;
  severity: ViolationSeverity;
  slide_index: number | null;
  message: string;
  field: string | null;
  before: any;
  after: any;
  repaired: boolean;
};

export type HookEvent = {
  phase: "pre" | "post";
  tool: string;
  mode: HookMode;
  decision: "allow" | "repair" | "deny";
  violations: Violation[];
  timestamp: string;
};

export type SlideScore = {
  index: number;
  score: number;
  issues: string[];
  suggestion: string | null;
};

export type QAReport = {
  aggregate_score: number;
  threshold: number;
  summary: string | null;
  slides: SlideScore[];
  cycles: number;
  failing_slide_indices: number[];
};

export type RunLog = {
  stem: string;
  profile: string;
  mode: HookMode;
  started_at: string;
  finished_at: string | null;
  retries: number;
  final_status: "ok" | "repaired" | "failed";
  events: HookEvent[];
  deck_path: string | null;
  error: string | null;
  qa: QAReport | null;
};

export async function regenerateSlide(
  stem: string,
  idx: number,
  instruction?: string
): Promise<{
  stem: string;
  slide_index: number;
  thumbnails: string[];
  qa: QAReport | null;
  filename: string;
}> {
  const r = await fetch(
    `${API}/decks/${encodeURIComponent(stem)}/slides/${idx}/regenerate`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ instruction: instruction || null }),
    }
  );
  if (!r.ok) throw new Error(await r.text());
  return r.json();
}

export async function getRun(stem: string): Promise<RunLog> {
  const r = await fetch(`${API}/runs/${encodeURIComponent(stem)}`, {
    cache: "no-store",
  });
  if (!r.ok) throw new Error("Run log not found");
  return r.json();
}

export async function listOutputs(): Promise<DeckOutput[]> {
  const r = await fetch(`${API}/outputs`, { cache: "no-store" });
  if (!r.ok) throw new Error("Failed to list outputs");
  return r.json();
}

export function downloadUrl(filename: string): string {
  return `${API}/outputs/${encodeURIComponent(filename)}`;
}

export function thumbUrl(stem: string, name: string): string {
  return `${API}/outputs/${encodeURIComponent(stem)}/thumbs/${encodeURIComponent(name)}`;
}
