import type { Location } from "./weather";
import { crashSummary, type TripResult } from "./trip";

interface Props {
  origin?: Location;
  destination?: Location;
  location: Location | null;
  picking?: "origin" | "destination";
  pick: (endpoint: "origin" | "destination") => void;
  setEndpoint: (endpoint: "origin" | "destination", point: Location) => void;
  plan: () => void;
  result?: TripResult;
  routeIndex: number;
  selectRoute: (index: number) => void;
  pending: boolean;
  error: string;
  clear: () => void;
  departure: string;
  setDeparture: (departure: string) => void;
}

const time = new Intl.DateTimeFormat(undefined, {
  hour: "2-digit", minute: "2-digit",
});

export function TripPlanner(props: Props) {
  const selectedLocation = props.location;
  const routes = props.result?.routes ?? [];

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
    <label className="imagery-picker">Departure time (optional)
      <input type="datetime-local" value={props.departure} onChange={(event) => props.setDeparture(event.currentTarget.value)} />
    </label>
    <div className="trip-actions">
      <button type="button" onClick={props.plan} disabled={props.pending || !props.origin || !props.destination}>
        {props.pending ? "Finding routes…" : "Find routes"}
      </button>
      {(props.origin || props.destination) && <button type="button" onClick={props.clear}>Clear trip</button>}
    </div>
    {props.pending && <p className="empty" role="status">Checking routes and official weather warnings…</p>}
    {props.error && <p className="empty" role="alert">{props.error}</p>}
    {props.result && !routes.length && <p className="empty">No driving route found between these points.</p>}
    {routes.length > 0 && <>
      <ul className="event-list">
        {routes.map((route, index) => <li key={index} className="trip-route">
          <button type="button" aria-pressed={index === props.routeIndex} onClick={() => props.selectRoute(index)}>
            {index === 0 ? "Fastest route" : `Alternative ${index}`}
          </button>
          <span>{(route.distance / 1000).toFixed(1)} km · {Math.round(route.duration / 60)} min · Arrive {time.format(new Date(route.arrivalAt))}</span>
          <span>{route.weather === "severe"
            ? `Severe warning: ${route.warning ?? "weather hazard"} around ${time.format(new Date(route.encounterAt ?? route.arrivalAt))}.`
            : route.weather === "unknown" ? "Official warning coverage is incomplete."
              : "No severe official warning found at sampled points."}</span>
          <span>{crashSummary(route, props.result?.crashHistory)}</span>
          {props.result?.suggestedIndex === index && <strong>Suggested alternative</strong>}
        </li>)}
      </ul>
      {routes[0]?.weather === "severe" && props.result?.suggestedIndex == null &&
        <p className="empty">No lower-exposure alternative could be confirmed.</p>}
      {props.result?.crashHistory && <p className="empty">
        Crash concentrations are places where past crashes were recorded close together. They are
        history, not a forecast, and not a risk rate. Crashes without a recorded position are not counted.
        Markers on the map show the selected route.
      </p>}
    </>}
  </section>;
}
