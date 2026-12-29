import { z } from "zod";

export const Manifest = z.object({
  partner: z.string(),
  consignmentId: z.string(),
  consigneePostcode: z.string().min(3),
  pieces: z.number().int().positive(),
  weightG: z.number().nonnegative(),
  note: z.string().optional(),
});

export function parse(raw: unknown) {
  const r = Manifest.safeParse(raw);
  if (!r.success) {
    return { ok: false as const, issues: r.error.issues };
  }
  return { ok: true as const, value: r.data };
}
