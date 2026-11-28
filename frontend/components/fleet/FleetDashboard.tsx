"use client";

import dynamic from "next/dynamic";
import { useCallback, useRef, useState } from "react";
import { useVehicles } from "@/hooks/useVehicles";
import { STATUS_ORDER, STATUS_STYLE, countByStatus } from "@/lib/format";
import { ConnectionBanner } from "./ConnectionBanner";
import { DeleteDialog } from "./DeleteDialog";
import { LastUpdated } from "./LastUpdated";
import { VehicleTable } from "./VehicleTable";

// Leaflet touches window on import, so the map only loads in the browser.
const FleetMap = dynamic(() => import("./FleetMap"), {
  ssr: false,
  loading: () => <div className="h-full min-h-80 animate-pulse rounded-xl bg-zinc-200 dark:bg-zinc-800" />,
});

export function FleetDashboard() {
  const { vehicles, lastSuccessAt, error, transport, remove } = useVehicles();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [pendingDelete, setPendingDelete] = useState<string | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [notice, setNotice] = useState("");
  const deleteTrigger = useRef<HTMLButtonElement | null>(null);
  const mapSection = useRef<HTMLElement>(null);

  // A selection survives polling only while the vehicle is still in the snapshot.
  const visibleSelection =
    selectedId && vehicles?.some((v) => v.vehicle_id === selectedId) ? selectedId : null;

  const selectFromList = useCallback((vehicleId: string) => {
    setSelectedId(vehicleId);
    mapSection.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, []);

  const closeDialog = () => {
    setPendingDelete(null);
    deleteTrigger.current?.focus();
  };

  const confirmDelete = async () => {
    if (!pendingDelete) return;
    setDeleting(true);
    try {
      const deleted = await remove(pendingDelete);
      setNotice(
        deleted
          ? `Vehículo ${pendingDelete} eliminado.`
          : `El vehículo ${pendingDelete} ya no existía. La lista se actualizó.`,
      );
      setPendingDelete(null);
      document.getElementById("fleet-heading")?.focus();
    } catch (failure) {
      setNotice(`No se pudo eliminar ${pendingDelete}: ${failure instanceof Error ? failure.message : "error"}.`);
      closeDialog();
    } finally {
      setDeleting(false);
    }
  };

  const counts = countByStatus(vehicles ?? []);

  return (
    <main className="mx-auto flex w-full max-w-[1600px] flex-1 flex-col gap-4 p-4 lg:h-dvh lg:p-6">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 id="fleet-heading" tabIndex={-1} className="text-2xl font-semibold tracking-tight outline-none">
            Monitoreo de flota
          </h1>
          <div className="flex flex-wrap items-center gap-x-3">
            <LastUpdated at={lastSuccessAt} />
            <span className="text-xs text-zinc-500 dark:text-zinc-400">
              {transport === "stream" ? "En vivo (SSE)" : "Consulta cada 5 s"}
            </span>
          </div>
        </div>
        <dl className="flex gap-2" aria-label="Vehículos por estado">
          {STATUS_ORDER.map((status) => (
            <div
              key={status}
              className="rounded-lg bg-white px-3 py-1.5 ring-1 ring-zinc-200 dark:bg-zinc-900 dark:ring-zinc-800"
            >
              <dt className="text-xs text-zinc-600 dark:text-zinc-400">
                <span aria-hidden="true" style={{ color: STATUS_STYLE[status].color }}>
                  {STATUS_STYLE[status].icon}
                </span>{" "}
                {status}
              </dt>
              <dd className="text-xl font-semibold tabular-nums">{counts[status]}</dd>
            </div>
          ))}
        </dl>
      </header>

      {error && <ConnectionBanner error={error} hasData={vehicles !== null} />}
      <p aria-live="polite" className="sr-only">
        {notice}
      </p>
      {notice && (
        <p className="flex items-center justify-between rounded-lg bg-zinc-900 px-4 py-2 text-sm text-white dark:bg-zinc-100 dark:text-zinc-900">
          {notice}
          <button type="button" onClick={() => setNotice("")} className="ml-4 min-h-8 px-2 font-medium underline">
            Cerrar
          </button>
        </p>
      )}

      <div className="grid flex-1 gap-4 lg:min-h-0 lg:grid-cols-[minmax(22rem,26rem)_1fr]">
        <section
          aria-label="Lista de vehículos"
          className="overflow-hidden rounded-xl bg-white ring-1 ring-zinc-200 lg:overflow-y-auto dark:bg-zinc-900 dark:ring-zinc-800"
        >
          {vehicles === null ? (
            <p className="p-6 text-sm text-zinc-600 dark:text-zinc-400">
              {error ? "No se pudo cargar la flota." : "Cargando vehículos…"}
            </p>
          ) : vehicles.length === 0 ? (
            <p className="p-6 text-sm text-zinc-600 dark:text-zinc-400">Aún no hay vehículos reportando.</p>
          ) : (
            <VehicleTable
              vehicles={vehicles}
              selectedId={visibleSelection}
              onSelect={selectFromList}
              onDelete={(vehicleId, trigger) => {
                deleteTrigger.current = trigger;
                setPendingDelete(vehicleId);
              }}
            />
          )}
        </section>
        <section ref={mapSection} aria-label="Mapa" className="h-[60vh] scroll-mt-4 lg:h-auto">
          <FleetMap vehicles={vehicles ?? []} selectedId={visibleSelection} onSelect={setSelectedId} />
        </section>
      </div>

      <DeleteDialog
        vehicleId={pendingDelete}
        busy={deleting}
        onCancel={closeDialog}
        onConfirm={confirmDelete}
      />
    </main>
  );
}
