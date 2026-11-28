"use client";

import { useEffect, useState } from "react";
import { formatAge } from "@/lib/format";

/** Owns the one-second tick so the rest of the panel only re-renders on new data. */
export function LastUpdated({ at }: { at: number | null }) {
  const [now, setNow] = useState<number | null>(null);
  useEffect(() => {
    const interval = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(interval);
  }, []);

  return (
    <p className="text-sm tabular-nums text-zinc-600 dark:text-zinc-400">
      Última actualización:{" "}
      <span className="font-medium text-zinc-900 dark:text-zinc-100">
        {at === null ? "pendiente" : formatAge((now ?? at) - at)}
      </span>
    </p>
  );
}
