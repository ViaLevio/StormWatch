import {
  CloudFog, CloudHail, CloudLightning, CloudRain, Layers3, Snowflake,
  Thermometer, TriangleAlert, Waves, Wind,
} from "lucide-react";
import { hazardLevels, hazardTitle, hazardTypes } from "./weather";

const icons = {
  HEAVY_RAIN: CloudRain,
  STRONG_WIND: Wind,
  SNOW: Snowflake,
  EXTREME_TEMPERATURE: Thermometer,
  HEAT_WARNING: Thermometer,
  COLD_WARNING: Snowflake,
  THUNDERSTORM: CloudLightning,
  FLOOD: Waves,
  HAIL: CloudHail,
  FOG: CloudFog,
  OTHER: TriangleAlert,
};

type HazardType = keyof typeof hazardTypes;

export function HazardIcon({ type, size = 16 }: { type: string; size?: number }) {
  const Icon = Object.hasOwn(icons, type) ? icons[type as HazardType] : icons.OTHER;
  return <Icon size={size} aria-hidden="true" />;
}

const severityColors = { MODERATE: "Yellow", HIGH: "Orange", CRITICAL: "Red" };

interface Props {
  severities: ReadonlySet<string>;
  onSeverity: (severity: string) => void;
  types: ReadonlySet<string>;
  range?: { km: number; onChange: (km: number) => void };
  onType: (type: string) => void;
  showRisk: boolean;
  onRisk: (show: boolean) => void;
  showWarnings: boolean;
  onWarnings: (show: boolean) => void;
}

export function HazardLegend({ types, onType, showRisk, onRisk, showWarnings, onWarnings, range, severities, onSeverity }: Props) {
  return <details className="layers">
    <summary><Layers3 size={16} aria-hidden="true" /> Map legend</summary>
    {range && <label className="hazard-radius">
      <span>Hazard radius <output>{range.km} km</output></span>
      <input type="range" min="1" max="100" value={range.km}
        aria-valuetext={`${range.km} kilometers`}
        onChange={(event) => range.onChange(event.currentTarget.valueAsNumber)} />
    </label>}
    <fieldset>
      <legend>Sources</legend>
      <label><i className="source-swatch" aria-hidden="true" /> Official warnings
        <input type="checkbox" checked={showWarnings} onChange={(event) => onWarnings(event.target.checked)} />
      </label>
      <label><i className="source-swatch forecast" aria-hidden="true" /> Forecast risk
        <input type="checkbox" checked={showRisk} onChange={(event) => onRisk(event.target.checked)} />
      </label>
    </fieldset>
    <fieldset className="severity-filter">
      <legend>Severity</legend>
      {Object.entries(severityColors).map(([level, color]) => <label key={level}>
        <i aria-hidden="true" style={{ background: hazardLevels[level as keyof typeof hazardLevels] }} />
        {color} · {hazardTitle(level)}
        <input type="checkbox" checked={severities.has(level)} onChange={() => onSeverity(level)} />
      </label>)}
    </fieldset>
    <fieldset className="hazard-types">
      <legend>Hazard types</legend>
      {Object.entries(hazardTypes).map(([type, label]) => <label key={type}>
        <HazardIcon type={type} /> {label}
        <input type="checkbox" checked={types.has(type)} onChange={() => onType(type)} />
      </label>)}
    </fieldset>

  </details>;
}
