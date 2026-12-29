import schema from "../schemas/locker_events.avsc";

export function accept(msg: Record<string, unknown>): boolean {
  return schema.fields.every((f) => typeof msg[f.name] === (f.type === "long" ? "number" : f.type));
}
