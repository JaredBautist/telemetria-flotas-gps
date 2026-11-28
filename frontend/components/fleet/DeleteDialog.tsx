"use client";

import { useEffect, useRef } from "react";

type Props = {
  vehicleId: string | null;
  busy: boolean;
  onCancel: () => void;
  onConfirm: () => void;
};

/** Native modal dialog: traps focus, closes on Escape and lets the caller restore focus. */
export function DeleteDialog({ vehicleId, busy, onCancel, onConfirm }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const element = dialog.current;
    if (!element) return;
    if (vehicleId && !element.open) element.showModal();
    if (!vehicleId && element.open) element.close();
  }, [vehicleId]);

  return (
    <dialog
      ref={dialog}
      aria-labelledby="delete-title"
      onCancel={(event) => {
        event.preventDefault();
        if (!busy) onCancel();
      }}
      className="m-auto w-[min(26rem,calc(100%-2rem))] rounded-xl border border-zinc-200 bg-white p-6 text-zinc-900 shadow-xl backdrop:bg-black/50 dark:border-zinc-700 dark:bg-zinc-900 dark:text-zinc-100"
    >
      <h2 id="delete-title" className="text-lg font-semibold">
        ¿Eliminar el vehículo {vehicleId}?
      </h2>
      <p className="mt-2 text-sm text-zinc-600 dark:text-zinc-400">
        Se borrarán su posición y todo su historial. Si vuelve a transmitir, aparecerá como un
        vehículo nuevo.
      </p>
      <div className="mt-6 flex justify-end gap-3">
        <button
          type="button"
          autoFocus
          disabled={busy}
          onClick={onCancel}
          className="min-h-11 rounded-lg px-4 text-sm font-medium ring-1 ring-zinc-300 hover:bg-zinc-100 disabled:opacity-50 dark:ring-zinc-600 dark:hover:bg-zinc-800"
        >
          Cancelar
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={onConfirm}
          className="min-h-11 rounded-lg bg-red-600 px-4 text-sm font-semibold text-white hover:bg-red-700 disabled:opacity-50"
        >
          {busy ? "Eliminando…" : "Eliminar"}
        </button>
      </div>
    </dialog>
  );
}
