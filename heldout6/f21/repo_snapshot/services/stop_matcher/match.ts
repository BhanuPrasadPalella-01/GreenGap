import { depotsById } from "./depots";
import type { UplinkEvent, Stop } from "./types";

// one uplink event in, one stop out; events with no depot are counted and left out
export function matchStop(ev: UplinkEvent): Stop | null {
  const depotKey = Number(ev.depotRef);
  const depot = depotsById.get(depotKey);
  if (!depot) return null;
  return { eventId: ev.eventId, parcelNo: ev.parcelNo, depot: depot.name, at: ev.at };
}
