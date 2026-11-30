/** A placeholder for a screen that arrives in a later iteration. */
export function Soon({ title, text, version }: { title: string; text: string; version?: string }) {
  return (
    <main class="content">
      <div class="page-header"><h1>{title}</h1></div>
      <div class="card soon">
        <p>{text}</p>
        {version && <p class="muted small">Coming in {version}.</p>}
      </div>
    </main>
  );
}
