import { describe, expect, it } from "vitest";
import { vehiclePath } from "./api";
import { countByStatus, formatAge, formatLocalTime } from "./format";

describe("vehiclePath", () => {
  it("keeps ordinary IDs literal", () => {
    expect(vehiclePath("VH-001")).toBe("VH-001");
  });

  it("matches the API encoding for special and reserved IDs", () => {
    expect(vehiclePath("A/B")).toBe("~QS9C");
    expect(vehiclePath("..")).toBe("~Li4");
    expect(vehiclePath("stream")).toBe("~c3RyZWFt");
    expect(vehiclePath("~")).toBe("~fg");
    expect(vehiclePath("camión")).toBe("~Y2FtacOzbg");
  });
});

describe("formatAge", () => {
  it("uses Spanish seconds and minutes", () => {
    expect(formatAge(400)).toBe("justo ahora");
    expect(formatAge(1000)).toBe("hace 1 segundo");
    expect(formatAge(3999)).toBe("hace 3 segundos");
    expect(formatAge(60_000)).toBe("hace 1 minuto");
    expect(formatAge(150_000)).toBe("hace 2 minutos");
  });
});

describe("formatLocalTime", () => {
  it("adds the day only for an earlier date", () => {
    const now = new Date(2026, 10, 28, 12, 0, 0);
    expect(formatLocalTime(new Date(2026, 10, 28, 9, 5, 7).toISOString(), now)).toMatch(/09:05:07/);
    expect(formatLocalTime(new Date(2026, 10, 27, 9, 5, 7).toISOString(), now)).toMatch(/27/);
  });
});

describe("countByStatus", () => {
  it("counts every status, including zero", () => {
    expect(countByStatus([{ status: "Detenido" }, { status: "Detenido" }])).toEqual({
      "En movimiento": 0,
      Detenido: 2,
      "Sin señal": 0,
    });
  });
});
