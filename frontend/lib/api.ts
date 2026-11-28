import type { Snapshot } from "./types";

export const API_URL = (
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000"
).replace(/\/+$/, "");

const LITERAL_SEGMENT = /^[A-Za-z0-9_.-]+$/;
const RESERVED_SEGMENTS = new Set([".", "..", "stream"]);

/** Path segment for an ID, using the API's `~` + unpadded base64url form for special IDs. */
export function vehiclePath(vehicleId: string): string {
  if (LITERAL_SEGMENT.test(vehicleId) && !RESERVED_SEGMENTS.has(vehicleId)) {
    return vehicleId;
  }
  const binary = String.fromCharCode(...new TextEncoder().encode(vehicleId));
  const encoded = btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  return `~${encoded}`;
}

export class ApiError extends Error {}

async function errorMessage(response: Response): Promise<string> {
  try {
    const body = await response.json();
    if (typeof body?.error === "string") return body.error;
  } catch {
    // Non-JSON gateway response: fall back to the status line.
  }
  return `Error HTTP ${response.status}`;
}

export async function fetchVehicles(signal: AbortSignal): Promise<Snapshot[]> {
  const response = await fetch(`${API_URL}/vehicles`, { signal, cache: "no-store" });
  if (!response.ok) throw new ApiError(await errorMessage(response));
  return response.json();
}

/** Delete a vehicle. Returns false when the API reports it was already absent. */
export async function deleteVehicle(vehicleId: string): Promise<boolean> {
  const response = await fetch(`${API_URL}/vehicles/${vehiclePath(vehicleId)}`, {
    method: "DELETE",
  });
  if (response.status === 204) return true;
  if (response.status === 404) return false;
  throw new ApiError(await errorMessage(response));
}
