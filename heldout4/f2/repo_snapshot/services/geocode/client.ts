const BASE = process.env.GEOCODER_URL ?? "https://geocoder.mapleaf.example/v2";
const MAX_TRIES = 3;

export async function resolve(address: string): Promise<Point | null> {
  const hit = cache.get(address);
  if (hit) return hit;
  for (let attempt = 1; attempt <= MAX_TRIES; attempt++) {
    const res = await fetch(`${BASE}/search?q=${encodeURIComponent(address)}`, { headers: auth() });
    if (res.ok) return cache.put(address, await res.json());
    if (res.status !== 429 && res.status < 500) return null;
    await sleep(attempt * 2000);
  }
  return null; // the caller sets the label aside
}
