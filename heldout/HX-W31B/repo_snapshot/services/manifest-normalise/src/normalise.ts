export function normalise(m: { consigneePostcode: string; weightG: number }) {
  return {
    ...m,
    consigneePostcode: m.consigneePostcode.replace(/\s+/g, "").toUpperCase(),
    weightKg: Math.round(m.weightG / 10) / 100,
  };
}
