export function ConfigurationScreen({ message }: { message: string }) {
  return (
    <main className="grid min-h-dvh place-items-center bg-canvas px-6">
      <div className="w-full max-w-lg rounded-panel border border-warning/30 bg-surface p-6">
        <p className="text-[0.6875rem] font-medium uppercase tracking-[0.18em] text-warning">
          Configuration error
        </p>
        <h1 className="mt-2 text-lg font-semibold text-foreground">
          Bitrex cannot start with this configuration
        </h1>
        <p className="mt-2 text-sm text-muted">{message}</p>
        <div className="mt-5 rounded border border-line bg-canvas p-3 text-xs text-muted">
          <p className="font-medium text-foreground">Fix the public environment configuration</p>
          <ul className="mt-1.5 list-disc space-y-1 pl-4">
            <li>
              <code className="font-mono text-foreground">NEXT_PUBLIC_DATA_MODE</code> must be{" "}
              <code className="font-mono">api</code> or <code className="font-mono">mock</code>.
            </li>
            <li>
              A production build refuses demo data unless{" "}
              <code className="font-mono text-foreground">NEXT_PUBLIC_ALLOW_MOCK=true</code> is set
              explicitly.
            </li>
          </ul>
        </div>
        <p className="mt-4 text-xs text-faint">
          The application does not fall back to demo data when the real API is unavailable.
        </p>
      </div>
    </main>
  );
}
