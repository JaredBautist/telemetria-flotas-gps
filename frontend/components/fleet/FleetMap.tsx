"use client";

import "leaflet/dist/leaflet.css";
import "maplibre-gl/dist/maplibre-gl.css";
import "@maplibre/maplibre-gl-leaflet";
import L from "leaflet";
import { setWorkerUrl } from "maplibre-gl";
import { useEffect, useRef, useState } from "react";
import { STATUS_STYLE, formatLocalTime } from "@/lib/format";
import type { Snapshot } from "@/lib/types";

// Bundling moves maplibre's chunk away from its worker, so serve the worker from public/.
setWorkerUrl("/maplibre-gl-worker.mjs");
const STYLE_URL = "https://tiles.openfreemap.org/styles/liberty";
const WEBGL_ERROR = "Este navegador no puede dibujar el mapa (WebGL no disponible).";
const BOGOTA: L.LatLngTuple = [4.675, -74.075];

type Props = {
  vehicles: Snapshot[];
  selectedId: string | null;
  onSelect: (vehicleId: string) => void;
};

function ring(selected: boolean): L.PathOptions {
  return selected ? { color: "#0284c7", weight: 4 } : { color: "#ffffff", weight: 2 };
}

/** Built with textContent so a hostile vehicle ID cannot inject markup. */
function popupContent(vehicle: Snapshot): HTMLElement {
  const root = document.createElement("div");
  const id = root.appendChild(document.createElement("strong"));
  id.textContent = vehicle.vehicle_id;
  const status = root.appendChild(document.createElement("div"));
  status.textContent = `${STATUS_STYLE[vehicle.status].icon} ${vehicle.status}`;
  status.style.color = STATUS_STYLE[vehicle.status].color;
  const seen = root.appendChild(document.createElement("div"));
  seen.textContent = `Última transmisión: ${formatLocalTime(vehicle.last_seen)}`;
  return root;
}

export default function FleetMap({ vehicles, selectedId, onSelect }: Props) {
  const container = useRef<HTMLDivElement>(null);
  const map = useRef<L.Map | null>(null);
  const markers = useRef(new Map<string, L.CircleMarker>());
  const framed = useRef(false);
  const onSelectRef = useRef(onSelect);
  const selectedRef = useRef(selectedId);
  const [mapError, setMapError] = useState<string | null>(() =>
    document.createElement("canvas").getContext("webgl2") || document.createElement("canvas").getContext("webgl")
      ? null
      : WEBGL_ERROR,
  );

  useEffect(() => {
    onSelectRef.current = onSelect;
  }, [onSelect]);

  useEffect(() => {
    if (!container.current) return;
    const instance = L.map(container.current, { center: BOGOTA, zoom: 12 });
    map.current = instance;
    if (!mapError) {
      const base = L.maplibreGL({ style: STYLE_URL }).addTo(instance);
      base.getMaplibreMap().on("error", () => setMapError("No se pudieron cargar los mosaicos del mapa."));
    }
    const registry = markers.current;
    return () => {
      instance.remove();
      map.current = null;
      registry.clear();
      framed.current = false;
    };
    // Runs once: a later tile error must not rebuild the map.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    const instance = map.current;
    if (!instance) return;
    const seen = new Set<string>();
    for (const vehicle of vehicles) {
      seen.add(vehicle.vehicle_id);
      const position: L.LatLngTuple = [vehicle.last_lat, vehicle.last_lng];
      const color = STATUS_STYLE[vehicle.status].color;
      let marker = markers.current.get(vehicle.vehicle_id);
      if (!marker) {
        marker = L.circleMarker(position, { radius: 9, weight: 2 })
          .bindPopup("", { autoPanPadding: [16, 16] })
          .on("click", () => onSelectRef.current(vehicle.vehicle_id))
          .addTo(instance);
        markers.current.set(vehicle.vehicle_id, marker);
      }
      marker.setLatLng(position);
      marker.setStyle({ fillColor: color, fillOpacity: 0.95, ...ring(vehicle.vehicle_id === selectedRef.current) });
      marker.setPopupContent(popupContent(vehicle));
    }
    for (const [vehicleId, marker] of markers.current) {
      if (!seen.has(vehicleId)) {
        marker.remove();
        markers.current.delete(vehicleId);
      }
    }
    if (!framed.current && vehicles.length > 0) {
      framed.current = true;
      const bounds = L.latLngBounds(vehicles.map((v) => [v.last_lat, v.last_lng]));
      instance.fitBounds(bounds, { padding: [40, 40], maxZoom: 15 });
    }
  }, [vehicles]);

  // Only a new selection pans and opens the popup; polling must not reopen a closed popup.
  useEffect(() => {
    selectedRef.current = selectedId;
    const instance = map.current;
    for (const [vehicleId, marker] of markers.current) {
      marker.setStyle(ring(vehicleId === selectedId));
    }
    const marker = selectedId ? markers.current.get(selectedId) : undefined;
    if (!instance || !marker) return;
    marker.bringToFront();
    if (!instance.getBounds().contains(marker.getLatLng())) instance.panTo(marker.getLatLng());
    marker.openPopup();
  }, [selectedId]);

  return (
    <div className="relative h-full min-h-80">
      <div
        ref={container}
        role="region"
        aria-label="Mapa de la flota"
        className="absolute inset-0 rounded-xl"
      />
      {mapError && (
        <p
          role="status"
          className="absolute inset-x-3 top-3 z-[1000] rounded-lg bg-amber-100 px-3 py-2 text-sm text-amber-950 shadow"
        >
          {mapError} La lista sigue disponible.
        </p>
      )}
    </div>
  );
}
