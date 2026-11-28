export type VehicleStatus = "En movimiento" | "Detenido" | "Sin señal";

/** One vehicle as returned by GET /vehicles and GET /vehicles/<id>. */
export type Snapshot = {
  vehicle_id: string;
  last_lat: number;
  last_lng: number;
  last_seen: string;
  status: VehicleStatus;
};
