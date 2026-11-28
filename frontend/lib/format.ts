import type { VehicleStatus } from "./types";

/** "hace 3 segundos" style age for the last successful refresh. */
export function formatAge(elapsedMs: number): string {
  const seconds = Math.max(0, Math.floor(elapsedMs / 1000));
  if (seconds < 1) return "justo ahora";
  if (seconds < 60) return `hace ${seconds} ${seconds === 1 ? "segundo" : "segundos"}`;
  const minutes = Math.floor(seconds / 60);
  return `hace ${minutes} ${minutes === 1 ? "minuto" : "minutos"}`;
}

const timeFormat = new Intl.DateTimeFormat("es-CO", {
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
});
const dateFormat = new Intl.DateTimeFormat("es-CO", {
  day: "2-digit",
  month: "short",
});

/** Local receipt time, with the day only when it is not today. */
export function formatLocalTime(iso: string, now = new Date()): string {
  const date = new Date(iso);
  const time = timeFormat.format(date);
  return date.toDateString() === now.toDateString()
    ? time
    : `${dateFormat.format(date)} ${time}`;
}

export function formatCoordinate(value: number): string {
  return value.toFixed(5);
}

export const STATUS_ORDER: VehicleStatus[] = ["En movimiento", "Detenido", "Sin señal"];

export const STATUS_STYLE: Record<
  VehicleStatus,
  { icon: string; color: string; badge: string }
> = {
  "En movimiento": {
    icon: "▶",
    color: "#16a34a",
    badge: "bg-green-100 text-green-800 ring-green-600/30 dark:bg-green-500/15 dark:text-green-300",
  },
  Detenido: {
    icon: "■",
    color: "#d97706",
    badge: "bg-amber-100 text-amber-900 ring-amber-600/30 dark:bg-amber-500/15 dark:text-amber-300",
  },
  "Sin señal": {
    icon: "✕",
    color: "#dc2626",
    badge: "bg-red-100 text-red-800 ring-red-600/30 dark:bg-red-500/15 dark:text-red-300",
  },
};

export function countByStatus(vehicles: { status: VehicleStatus }[]) {
  const counts = { "En movimiento": 0, Detenido: 0, "Sin señal": 0 };
  for (const vehicle of vehicles) counts[vehicle.status] += 1;
  return counts;
}
