const MAX_STOPS_PER_ROUND = 140;

export function assign(labels: Label[], rounds: Round[]): Round[] {
  for (const label of labels) {
    const round = nearest(rounds, label.point);
    if (round.stops.length < MAX_STOPS_PER_ROUND) round.stops.push(label);
    else openNew(rounds, label);
  }
  return rounds;
}
