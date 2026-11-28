"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { API_URL, deleteVehicle, fetchVehicles } from "@/lib/api";
import type { Snapshot } from "@/lib/types";

export const POLL_INTERVAL_MS = 5000;

export type Transport = "stream" | "polling";

type FleetState = {
  vehicles: Snapshot[] | null;
  lastSuccessAt: number | null;
  error: string | null;
  transport: Transport;
};

/**
 * Keeps the fleet current. It listens to GET /vehicles/stream (SSE) and, if the stream fails,
 * switches for good to polling GET /vehicles five seconds after each request settles.
 * A delete invalidates older in-flight responses so they cannot bring back the removed row.
 */
export function useVehicles() {
  const [state, setState] = useState<FleetState>({
    vehicles: null,
    lastSuccessAt: null,
    error: null,
    transport: "stream",
  });
  const generation = useRef(0);
  const controller = useRef<AbortController | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const source = useRef<EventSource | null>(null);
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
      setState((previous) => ({ ...previous, vehicles, lastSuccessAt: Date.now(), error: null }));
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

  const startPolling = useCallback(() => {
    source.current?.close();
    source.current = null;
    setState((previous) => ({ ...previous, transport: "polling" }));
    refresh();
  }, [refresh]);

  useEffect(() => {
    scheduled.current = refresh;
    active.current = true;
    // Start from a task so nothing sets state inside the effect body.
    timer.current = setTimeout(() => {
      if (typeof EventSource === "undefined") return startPolling();
      const stream = new EventSource(`${API_URL}/vehicles/stream`);
      source.current = stream;
      stream.addEventListener("snapshot", (event) => {
        const vehicles: Snapshot[] = JSON.parse(event.data);
        setState((previous) => ({ ...previous, vehicles, lastSuccessAt: Date.now(), error: null }));
      });
      // EventSource would retry on its own; one predictable polling loop is easier to reason about.
      stream.onerror = startPolling;
    }, 0);
    return () => {
      active.current = false;
      source.current?.close();
      controller.current?.abort();
      if (timer.current) clearTimeout(timer.current);
    };
  }, [refresh, startPolling]);

  /** Returns true if this call deleted it, false if it was already gone. Throws on other errors. */
  const remove = useCallback(
    async (vehicleId: string) => {
      const deleted = await deleteVehicle(vehicleId);
      generation.current += 1;
      setState((previous) => ({
        ...previous,
        vehicles: previous.vehicles?.filter((v) => v.vehicle_id !== vehicleId) ?? null,
      }));
      // The stream pushes a fresh snapshot after the delete; polling has to ask for it.
      if (!source.current) refresh();
      return deleted;
    },
    [refresh],
  );

  return { ...state, remove };
}
