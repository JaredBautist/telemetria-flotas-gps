"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { deleteVehicle, fetchVehicles } from "@/lib/api";
import type { Snapshot } from "@/lib/types";

export const POLL_INTERVAL_MS = 5000;

type FleetState = {
  vehicles: Snapshot[] | null;
  lastSuccessAt: number | null;
  error: string | null;
};

/**
 * Polls GET /vehicles: one request in flight, the next one 5 s after the previous settles.
 * A delete invalidates older in-flight responses so they cannot resurrect the removed row.
 */
export function useVehicles() {
  const [state, setState] = useState<FleetState>({
    vehicles: null,
    lastSuccessAt: null,
    error: null,
  });
  const generation = useRef(0);
  const controller = useRef<AbortController | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const active = useRef(true);
  // The timer calls through a ref because a callback cannot reference itself while declared.
  const scheduled = useRef<() => void>(() => {});

  const refresh = useCallback(async () => {
    if (timer.current) clearTimeout(timer.current);
    controller.current?.abort();
    const request = new AbortController();
    controller.current = request;
    const requestGeneration = generation.current;
    try {
      const vehicles = await fetchVehicles(request.signal);
      if (requestGeneration !== generation.current) return;
      setState({ vehicles, lastSuccessAt: Date.now(), error: null });
    } catch (error) {
      if (request.signal.aborted || requestGeneration !== generation.current) return;
      const message =
        error instanceof TypeError
          ? "El servidor no responde"
          : error instanceof Error
            ? error.message
            : "Error desconocido";
      setState((previous) => ({ ...previous, error: message }));
    }
    if (active.current && controller.current === request) {
      timer.current = setTimeout(() => scheduled.current(), POLL_INTERVAL_MS);
    }
  }, []);

  useEffect(() => {
    scheduled.current = refresh;
    active.current = true;
    // Start from a task so the first fetch never sets state inside the effect body.
    timer.current = setTimeout(refresh, 0);
    return () => {
      active.current = false;
      controller.current?.abort();
      if (timer.current) clearTimeout(timer.current);
    };
  }, [refresh]);

  /** Returns true if this call deleted it, false if it was already gone. Throws on other errors. */
  const remove = useCallback(
    async (vehicleId: string) => {
      const deleted = await deleteVehicle(vehicleId);
      generation.current += 1;
      setState((previous) => ({
        ...previous,
        vehicles: previous.vehicles?.filter((v) => v.vehicle_id !== vehicleId) ?? null,
      }));
      refresh();
      return deleted;
    },
    [refresh],
  );

  return { ...state, remove };
}
