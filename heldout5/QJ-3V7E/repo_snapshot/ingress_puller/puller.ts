import { PubSub } from "@google-cloud/pubsub";

const TICK_BUDGET_MS = 270_000;
const sub = new PubSub().subscription("handheld-sub", {
  flowControl: { maxMessages: 5000 },
});

export async function tick(write: (rows: Buffer[]) => Promise<void>) {
  const stopAt = Date.now() + TICK_BUDGET_MS;
  while (Date.now() < stopAt && (await pullOnce(sub, write))) {}
}
