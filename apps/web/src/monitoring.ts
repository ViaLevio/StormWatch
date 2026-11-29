import type { Hazard, Hazards } from "./weather";

const ranks: Record<string, number> = { MODERATE: 1, HIGH: 2, CRITICAL: 3 };
const day = 24 * 60 * 60 * 1000;

export type RiskEntries = Record<string, { hazard: Hazard; lowerChecks: number }>;

export function riskRank(hazard?: Hazard): number {
  return hazard ? ranks[hazard.severity] ?? 0 : 0;
}

export function evaluateRisk(previous: RiskEntries, feed: Hazards, now: number) {
  const entries: RiskEntries = {};
  const escalations: Hazard[] = [];
  const candidates = new Map<string, Hazard>();
  const incomplete = feed.partial || feed.stale;
  if (!feed.stale) {
    for (const hazard of feed.hazards) {
      if (hazard.status === "EXPIRED" || hazard.status === "CANCELLED"
          || Date.parse(hazard.startsAt) > now + day
          || (hazard.endsAt && Date.parse(hazard.endsAt) <= now)) continue;
      const key = hazard.temperatureKind ? `${hazard.type}:${hazard.temperatureKind}` : hazard.type;
      if (riskRank(hazard) > riskRank(candidates.get(key))) candidates.set(key, hazard);
    }
  }

  for (const key of new Set([...Object.keys(previous), ...candidates.keys()])) {
    const prior = previous[key];
    const next = candidates.get(key);
    if (prior && riskRank(next) < riskRank(prior.hazard)) {
      const lowerChecks = incomplete ? 0 : prior.lowerChecks + 1;
      if (lowerChecks < 2) {
        entries[key] = { hazard: prior.hazard, lowerChecks };
        continue;
      }
    }
    if (next) {
      entries[key] = { hazard: next, lowerChecks: 0 };
      if (riskRank(next) >= 2 && riskRank(next) > riskRank(prior?.hazard)) escalations.push(next);
    }
  }
  return { entries, escalations };
}
