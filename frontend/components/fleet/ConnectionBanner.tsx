export function ConnectionBanner({ error, hasData }: { error: string; hasData: boolean }) {
  return (
    <div
      role="alert"
      className="rounded-lg border border-red-300 bg-red-50 px-4 py-3 text-sm text-red-900 dark:border-red-500/40 dark:bg-red-500/10 dark:text-red-200"
    >
      <strong className="font-semibold">Sin conexión con el API.</strong> {error}.{" "}
      {hasData
        ? "Se muestran los últimos datos recibidos. Reintentando cada 5 segundos."
        : "Reintentando cada 5 segundos."}
    </div>
  );
}
