import { STATUS_STYLE } from "@/lib/format";
import type { VehicleStatus } from "@/lib/types";

export function StatusBadge({ status }: { status: VehicleStatus }) {
  const style = STATUS_STYLE[status];
  return (
    <span
      className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-semibold ring-1 ring-inset ${style.badge}`}
    >
      <span aria-hidden="true">{style.icon}</span>
      {status}
    </span>
  );
}
