export default function Home() {
  return (
    <div className="space-y-6">
      <section>
        <h1 className="text-3xl font-semibold tracking-tight">Welcome.</h1>
        <p className="mt-2 text-muted">
          Drop your past decks into the knowledge base, build a style profile,
          and start generating new presentations that match.
        </p>
      </section>

      <section className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <a
          href="/knowledge-base"
          className="rounded-xl border p-5 transition hover:border-fg/30"
        >
          <div className="text-sm uppercase tracking-wide text-muted">
            Step 1
          </div>
          <div className="mt-1 text-lg font-medium">Knowledge base</div>
          <p className="mt-2 text-sm text-muted">
            Upload .pptx files; build a style profile.
          </p>
        </a>
        <a
          href="/style-guide"
          className="rounded-xl border p-5 transition hover:border-fg/30"
        >
          <div className="text-sm uppercase tracking-wide text-muted">
            Step 2
          </div>
          <div className="mt-1 text-lg font-medium">Style guide</div>
          <p className="mt-2 text-sm text-muted">
            Add free-form rules the agent must obey.
          </p>
        </a>
        <a
          href="/generate"
          className="rounded-xl border p-5 transition hover:border-fg/30"
        >
          <div className="text-sm uppercase tracking-wide text-muted">
            Step 3
          </div>
          <div className="mt-1 text-lg font-medium">Generate</div>
          <p className="mt-2 text-sm text-muted">
            Produce a deck that matches your style.
          </p>
        </a>
      </section>
    </div>
  );
}
