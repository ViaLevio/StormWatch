import type { Location } from "./weather";
import { demoComparison, googleDirectionsUrl } from "./trip";

interface Props {
  origin?: Location;
  destination?: Location;
  location: Location | null;
  picking?: "origin" | "destination";
  pick: (endpoint: "origin" | "destination") => void;
  setEndpoint: (endpoint: "origin" | "destination", point: Location) => void;
  loadDemo: () => void;
  clear: () => void;
  demo: boolean;
  departure: string;
  setDeparture: (departure: string) => void;
}

const time = new Intl.DateTimeFormat(undefined, {
  hour: "2-digit", minute: "2-digit", timeZone: "UTC",
});

export function TripPlanner(props: Props) {
  const selectedLocation = props.location;
  const routes = props.demo ? demoComparison(props.departure) : [];
  const lowerExposure = routes.some((route) => route.weather === "warning") &&
    routes.filter((route) => route.weather === "no-overlap").sort((a, b) => a.minutes - b.minutes)[0];

  return <section className="sidebar-section">
    <div className="section-title"><h2>Trip planner</h2></div>
    <div className="trip-endpoints">
      {(["origin", "destination"] as const).map((name) => {
        const point = props[name];
        const label = name === "origin" ? "Origin" : "Destination";
        return <div className="trip-endpoint" key={name}>
          <strong>{label}</strong>
          <span>{point ? point.name ?? `${point.latitude.toFixed(4)}°, ${point.longitude.toFixed(4)}°` : "Choose a point"}</span>
          <button type="button" onClick={() => props.pick(name)} aria-pressed={props.picking === name}>
            {props.picking === name ? `Cancel ${name} selection` : `Pick ${name} on map`}
          </button>
          {selectedLocation && <button type="button" onClick={() => props.setEndpoint(name, selectedLocation)}>
            Use selected location as {name}
          </button>}
        </div>;
      })}
    </div>
    {props.demo && <label className="imagery-picker">Demo departure time (UTC)
      <input type="datetime-local" value={props.departure} onChange={(event) => props.setDeparture(event.currentTarget.value)} />
    </label>}
    <div className="trip-actions">
      <button type="button" onClick={props.loadDemo}>Load Sofia–Plovdiv demo</button>
      {(props.origin || props.destination) && <button type="button" onClick={props.clear}>Clear trip</button>}
    </div>
    {props.demo ? <>
      <p className="empty">Sample routes and weather. The shaded area is a demo warning for heavy rain, valid 12:30–13:10 UTC on 28 Nov 2026.</p>
      <ul className="event-list">
        {routes.map((route) => <li key={route.id} className="trip-route">
          <strong>{route.name}</strong>
          <span>{route.km} km · {route.minutes} min · Arrive {time.format(route.arrival)} UTC</span>
          <span>{route.weather === "warning" && route.encounter !== null
            ? `Sample heavy rain warning around ${time.format(route.encounter)} UTC. Passage time is approximate.`
            : route.weather === "unknown" ? "Weather unknown for part of this trip."
              : "No overlap with the sample warning."}</span>
          {lowerExposure && lowerExposure.id === route.id && <span>Lower predicted exposure in this demo.</span>}
        </li>)}
      </ul>
    </> : <p className="empty">Open Google Maps for live routes and arrival estimates. Use the demo to try weather comparison.</p>}
    {props.destination && <p className="empty"><a href={googleDirectionsUrl(props.destination, props.origin)}
      target="_blank" rel="noreferrer">Open in Google Maps</a>{props.demo && " · Google Maps may choose a different route."}</p>}
  </section>;
}
