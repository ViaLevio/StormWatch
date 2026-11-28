import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity, ChevronRight, CloudRain, CloudSun, Eye, Layers3, LocateFixed,
  MapPin, Radio, ShieldAlert, Thermometer, TriangleAlert, Wind, X, Zap,
} from "lucide-react";
import { apiMode, getWeather } from "./data";
import { ImageryControls, useImagery } from "./ImageryControls";
import { WeatherMap } from "./WeatherMap";
import {
  coversDemo, displayTime, getDeviceLocation, hazardTitle, mapFeatures, SOFIA,
  type Hazard, type Location,
} from "./weather";
import "./theme.css";

function Dashboard() {
  const [location, setLocation] = useState<Location | null>(null);
  const imagery = useImagery(location);
  const [weather, setWeather] = useState<Awaited<ReturnType<typeof getWeather>>>();
  const [showHazards, setShowHazards] = useState(true);
  const [showWarnings, setShowWarnings] = useState(true);
  const [selected, setSelected] = useState<string>();
  const [failed, setFailed] = useState(false);
  const [loading, setLoading] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [locationMessage, setLocationMessage] = useState("");
  const [locating, setLocating] = useState(false);
  const locationRequest = useRef(0);

  const chooseLocation = useCallback((next: Location) => {
    locationRequest.current += 1;
    setLocating(false);
    setLocationMessage("");
    setLocation(next);
    setWeather(undefined);
    setLoading(true);
    setFailed(false);
    setSelected(undefined);
  }, []);

  const locate = useCallback(() => {
    if (!navigator.geolocation) {
      setLocationMessage("Location is unavailable in this browser. Select a point on the map.");
      return;
    }
    const request = ++locationRequest.current;
    setLocating(true);
    setLocationMessage("");
    getDeviceLocation(navigator.geolocation).then(
      (next) => {
        if (request === locationRequest.current) chooseLocation(next);
      },
      () => {
        if (request !== locationRequest.current) return;
        setLocationMessage("Location access is unavailable. Select a point on the map.");
        setLocating(false);
      },
    );
  }, [chooseLocation]);

  useEffect(() => {
    locate();
    return () => { locationRequest.current += 1; };
  }, [locate]);

  useEffect(() => {
    if (!location) return;
    const controller = new AbortController();
    getWeather(location, 25, controller.signal).then(
      (data) => {
        if (!controller.signal.aborted) {
          setWeather(data);
          setLoading(false);
        }
      },
      () => {
        if (!controller.signal.aborted) {
          setFailed(true);
          setLoading(false);
        }
      },
    );
    return () => controller.abort();
  }, [location, attempt]);

  const events = useMemo(() => {
    const warnings = weather?.warnings.features.map((feature) => feature.properties) ?? [];
    const warningsById = new Set(warnings.map((warning) => warning.id));
    const hazards = weather?.summary.hazards.hazards.filter((hazard) => !warningsById.has(hazard.id)) ?? [];
    return [...warnings, ...hazards];
  }, [weather]);
  const features = useMemo(() => mapFeatures(events, showHazards, showWarnings), [events, showHazards, showWarnings]);
  const visibleIds = new Set(features.features.map((feature) => feature.properties?.id));
  const visibleEvents = events.filter((event) => visibleIds.has(event.id));
  const active = visibleEvents.find((event) => event.id === selected);
  const observation = weather?.summary.current.observation;
  const forecasts = weather?.summary.forecast.forecasts ?? [];
  const nextForecast = forecasts[0];
  const featuredTemperature = observation?.temperatureC ?? (!observation ? nextForecast?.temperatureC : null);
  const alertsUnavailable = weather?.summary.hazards.partial || weather?.warnings.partial;
  const pointLabel = location?.name ?? (location ? "Selected location" : "Choose a location");
  const outsideDemo = Boolean(location && !apiMode && !coversDemo(location));
  const synthetic = !apiMode || observation?.source.provider === "fixture" ||
    forecasts.some((forecast) => forecast.source.provider === "fixture") ||
    events.some((event) => event.source.provider === "fixture");

  return <div className="shell">
    <header className="topbar">
      <div className="brand"><span className="brand-icon"><Zap size={21} fill="currentColor" /></span> StormWatch</div>
      <div className="topbar-center"><Activity size={15} /> Weather map</div>
      <div className="dataset"><Radio size={15} /> {synthetic ? "Demo data" : forecasts.length || observation ? "Weather feed" : "Weather map"}</div>
    </header>

    <main className="dashboard">
      <section className="map-panel" aria-label="Weather map">
        <WeatherMap location={location} features={features} imagery={imagery.overlay} onLocation={chooseLocation} onHazard={setSelected} />
        <div className="map-toolbar">
          <div className="location-caption">
            <MapPin size={19} />
            <div><strong>{pointLabel}{location?.name === "Sofia" && ", Bulgaria"}</strong>
              <span>{location ? `${location.latitude.toFixed(4)}°, ${location.longitude.toFixed(4)}°` : "Use your device or select a map point"}</span></div>
          </div>
          <div className="location-actions">
            {location !== SOFIA && <button onClick={() => chooseLocation(SOFIA)}>{synthetic ? "Sofia demo" : "Sofia"}</button>}
            <button onClick={locate} disabled={locating}><LocateFixed size={17} />{locating ? "Locating…" : "Use my location"}</button>
          </div>
          {locationMessage && <p role="status" className="location-notice">{locationMessage}</p>}
        </div>
        <div className="map-legend" aria-label="Map legend">
          <span><i className="hazard-dot"/> Hazard</span><span><i className="warning-dot"/> Official warning</span>
        </div>
        <fieldset className="layers">
          <legend><Layers3 size={16} /> Map layers</legend>
          <label><span className="hazard-dot" /> Hazards <input type="checkbox" checked={showHazards} onChange={(event) => setShowHazards(event.target.checked)} /></label>
          <label><span className="warning-dot" /> Official warnings <input type="checkbox" checked={showWarnings} onChange={(event) => setShowWarnings(event.target.checked)} /></label>
        </fieldset>
      </section>

      <aside className="weather-sidebar" aria-label="Weather details">
        <section className="current-section">
          <div className="section-eyebrow"><MapPin size={14} /> {pointLabel}</div>
          <h1>Weather overview</h1>
          {synthetic && <p className="demo-note">Sample data for the Sofia area.</p>}
          {!location && !synthetic && <p className="empty">Allow device location or select a point to see its forecast.</p>}
          {loading && <p className="empty" role="status">Loading conditions…</p>}
          {failed && <div className="empty" role="alert">Weather data is unavailable. <button className="text-button" onClick={() => { setFailed(false); setLoading(true); setAttempt(attempt + 1); }}>Retry</button></div>}
          {outsideDemo && !loading && !failed && <p className="empty">This point is outside the demo coverage. Select Sofia to see sample weather.</p>}
          {location && !outsideDemo && !failed && !loading && (
            <div className="conditions">
              <div className="conditions-top">
                <div><p>{!observation && nextForecast ? "Next forecast" : "Current conditions"}</p>
                  <strong>{featuredTemperature == null ? "—" : `${Math.round(featuredTemperature)}°`}</strong></div>
                <CloudSun size={46} strokeWidth={1.35} />
              </div>
              {observation ? <div className="conditions-meta">
                <span>Observed {displayTime(observation.observedAt)}</span>
                {weather?.summary.current.stale && <span className="stale">Stale</span>}
              </div> : <div className="conditions-meta">
                {nextForecast ? `Valid ${displayTime(nextForecast.validAt)}` : "No observation available"}
              </div>}
            </div>
          )}
          {!!(weather?.summary.partial || weather?.summary.stale || weather?.warnings.partial || weather?.warnings.stale) && (
            <div className="availability" role="status"><TriangleAlert size={15} /> Some weather sources may be incomplete or delayed.</div>
          )}
        </section>

        <section className="sidebar-section">
          <div className="section-title"><h2>Forecast</h2><CloudRain size={17} /></div>
          {forecasts.length ? <ul className="forecast-list">
            {forecasts.slice(0, 8).map((forecast) => <li key={forecast.validAt}>
              <strong>{displayTime(forecast.validAt)}</strong>
              {forecast.temperatureC != null && <span title="Temperature"><Thermometer size={15} /> {forecast.temperatureC} °C</span>}
              {forecast.windSpeedKmPerHour != null && <span title="Wind speed"><Wind size={15} /> {forecast.windSpeedKmPerHour} km/h</span>}
              <span title="Precipitation"><CloudRain size={15} /> {forecast.precipitationMmPerHour ?? "—"}{forecast.precipitationMmPerHour != null ? " mm/h" : ""}</span>
              <span title="Visibility"><Eye size={15} /> {forecast.visibilityM ?? "—"}{forecast.visibilityM != null ? " m" : ""}</span>
              <small className="forecast-source">{forecast.source.provider === "Open-Meteo"
                ? <a href="https://open-meteo.com/" target="_blank" rel="noreferrer">{forecast.source.attribution}</a>
                : forecast.source.attribution}</small>
            </li>)}
          </ul> : <p className="empty">No forecast to display.</p>}
        </section>

        <section className="sidebar-section">
          <div className="section-title">
            <h2>Hazards & warnings</h2><span className="count">{visibleEvents.length}</span>
          </div>
          {weather && !visibleEvents.length && <p className="empty">{alertsUnavailable ? "Hazard and warning data is unavailable." : "No events on the selected layers."}</p>}
          <ul className="event-list">
            {visibleEvents.map((event) => <li key={event.id}>
              <button className={event.id === selected ? "event selected" : "event"} onClick={() => setSelected(event.id)} aria-pressed={event.id === selected}>
                <span className={event.origin === "OFFICIAL" ? "event-icon official" : "event-icon"}>
                  {event.origin === "OFFICIAL" ? <ShieldAlert size={18} /> : event.type === "FOG" ? <Wind size={18} /> : <CloudRain size={18} />}
                </span>
                <span className="event-body"><strong>{hazardTitle(event.type)}</strong><small>{event.origin === "OFFICIAL" ? "Official warning" : hazardTitle(event.status)}</small></span>
                <ChevronRight size={16} className="event-arrow" />
              </button>
            </li>)}
          </ul>
          {active && <EventDetails event={active} onClose={() => setSelected(undefined)} />}
        </section>
        <ImageryControls imagery={imagery} />
        {observation && <footer className="source">Source · {observation.source.attribution}</footer>}
      </aside>
    </main>
  </div>;
}

function EventDetails({ event, onClose }: { event: Hazard; onClose: () => void }) {
  return <div className="event-details">
    <div className="section-title"><h3>{hazardTitle(event.type)}</h3><button className="icon-button" aria-label="Close event details" onClick={onClose}><X size={17}/></button></div>
    <dl>
      <div><dt>Status</dt><dd>{hazardTitle(event.status)}</dd></div>
      <div><dt>Risk</dt><dd>{hazardTitle(event.severity)}</dd></div>
      <div><dt>Starts</dt><dd>{displayTime(event.startsAt)}</dd></div>
      {event.issuer && <div><dt>Issuer</dt><dd>{event.issuer}</dd></div>}
      {event.authoritySeverity && <div><dt>Authority level</dt><dd>{event.authoritySeverity}</dd></div>}
      <div><dt>Source</dt><dd>{event.source.attribution}</dd></div>
    </dl>
    {event.description && <p>{event.description}</p>}
  </div>;
}

const root = document.getElementById("root");
if (!root) throw new Error("Missing application root");
createRoot(root).render(<Dashboard />);
