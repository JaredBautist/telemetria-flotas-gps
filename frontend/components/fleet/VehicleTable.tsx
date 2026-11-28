import { formatCoordinate, formatLocalTime } from "@/lib/format";
import type { Snapshot } from "@/lib/types";
import { StatusBadge } from "./StatusBadge";

type Props = {
  vehicles: Snapshot[];
  selectedId: string | null;
  onSelect: (vehicleId: string) => void;
  onDelete: (vehicleId: string, trigger: HTMLButtonElement) => void;
};

const actionClass =
  "min-h-11 rounded-lg px-3 text-sm font-medium ring-1 ring-inset focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-sky-500";

export function VehicleTable({ vehicles, selectedId, onSelect, onDelete }: Props) {
  return (
    <ul className="divide-y divide-zinc-200 dark:divide-zinc-800" aria-label="Vehículos">
      {vehicles.map((vehicle) => {
        const selected = vehicle.vehicle_id === selectedId;
        return (
          <li
            key={vehicle.vehicle_id}
            aria-current={selected ? "true" : undefined}
            className={`grid grid-cols-[1fr_auto] gap-x-3 gap-y-2 px-4 py-3 ${
              selected ? "bg-sky-50 dark:bg-sky-500/10" : ""
            }`}
          >
            <div className="min-w-0">
              <p className="truncate text-base font-semibold tabular-nums" title={vehicle.vehicle_id}>
                {vehicle.vehicle_id}
              </p>
              <p className="mt-0.5 text-xs tabular-nums text-zinc-600 dark:text-zinc-400">
                {formatCoordinate(vehicle.last_lat)}, {formatCoordinate(vehicle.last_lng)}
              </p>
            </div>
            <div className="text-right">
              <StatusBadge status={vehicle.status} />
              <p className="mt-1 text-xs tabular-nums text-zinc-600 dark:text-zinc-400">
                <span className="sr-only">Última transmisión: </span>
                <time dateTime={vehicle.last_seen}>{formatLocalTime(vehicle.last_seen)}</time>
              </p>
            </div>
            <div className="col-span-2 flex gap-2">
              <button
                type="button"
                onClick={() => onSelect(vehicle.vehicle_id)}
                aria-pressed={selected}
                className={`${actionClass} ring-zinc-300 hover:bg-zinc-100 dark:ring-zinc-700 dark:hover:bg-zinc-800`}
              >
                Ver en mapa
              </button>
              <button
                type="button"
                onClick={(event) => onDelete(vehicle.vehicle_id, event.currentTarget)}
                className={`${actionClass} text-red-700 ring-red-300 hover:bg-red-50 dark:text-red-300 dark:ring-red-500/40 dark:hover:bg-red-500/10`}
              >
                Eliminar<span className="sr-only"> {vehicle.vehicle_id}</span>
              </button>
            </div>
          </li>
        );
      })}
    </ul>
  );
}
