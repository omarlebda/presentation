import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "AI Presentation Generator",
  description: "Style-aware deck generation powered by Claude",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body className="font-sans antialiased min-h-screen" suppressHydrationWarning>
        <div className="mx-auto max-w-6xl px-6 py-8">
          <header className="mb-8 flex items-center justify-between">
            <a href="/" className="text-lg font-semibold tracking-tight">
              AI Presentation Generator
            </a>
            <nav className="flex gap-4 text-sm text-muted">
              <a className="hover:text-fg" href="/knowledge-base">
                Knowledge base
              </a>
              <a className="hover:text-fg" href="/style-guide">
                Style guide
              </a>
              <a className="hover:text-fg" href="/generate">
                Generate
              </a>
            </nav>
          </header>
          <main>{children}</main>
        </div>
      </body>
    </html>
  );
}
