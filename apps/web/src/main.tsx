import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Activity, ChevronRight, CloudRain, CloudSun, Eye, LocateFixed,
  MapPin, Radio, Thermometer, TriangleAlert, Wind, X, Zap,
} from "lucide-react";
import { apiMode, getWeather } from "./data";
import { HazardIcon, HazardLegend } from "./HazardLegend";
import { ImageryControls, useImagery } from "./ImageryControls";
import { SatelliteObservations } from "./SatelliteObservations";
import { TripPlanner } from "./TripPlanner";
import { demoDeparture, demoDestination, demoOrigin, tripFeatures } from "./trip";
import { WeatherMap } from "./WeatherMap";
import {
  coversDemo, displayEventTime, displayTime, getDeviceLocation, hazardDisplayType, hazardLevels, hazardTitle, hazardTypes, mapFeatures, SOFIA,
  type Hazard, type Location,
} from "./weather";
import "./theme.css";

const weatherSections = [
  ["overview", "Overview"],
  ["trip", "Trip planner"],
  ["forecast", "Forecast"],
  ["warnings", "Hazards & warnings"],
  ["imagery", "Radar & satellite"],
  ["observations", "Satellite observations"],
  ["credits", "Data credits"],
] as const;

function Dashboard() {
  const [openSection, setOpenSection] = useState<(typeof weatherSections)[number][0] | null>("overview");
  const [tripOrigin, setTripOrigin] = useState<Location>();
  const [tripDestination, setTripDestination] = useState<Location>();
  const [tripPicking, setTripPicking] = useState<"origin" | "destination">();
  const [tripDemo, setTripDemo] = useState(false);
  const [departure, setDeparture] = useState("");
  const tripOpen = openSection === "trip";
  const tripOverlay = useMemo(() => tripOpen ? tripFeatures(tripOrigin, tripDestination, tripDemo) : undefined,
    [tripDestination, tripOrigin, tripDemo, tripOpen]);
  const [location, setLocation] = useState<Location | null>(null);
  const imagery = useImagery(location);
  const [weather, setWeather] = useState<Awaited<ReturnType<typeof getWeather>>>();
  const [radius, setRadius] = useState(25);
  const [appliedRadius, setAppliedRadius] = useState(25);
  const [resultRadius, setResultRadius] = useState(25);
  const [showHazards, setShowHazards] = useState(true);
  const [showWarnings, setShowWarnings] = useState(true);
  const [types, setTypes] = useState(() => new Set(Object.keys(hazardTypes)));
  const [selected, setSelected] = useState<{ id: string; onMap: boolean }>();
  const [failed, setFailed] = useState(false);
  const [loading, setLoading] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [locationMessage, setLocationMessage] = useState("");
  const [pickingLocation, setPickingLocation] = useState(false);
  const [locating, setLocating] = useState(false);
  const locationRequest = useRef(0);

  const chooseLocation = useCallback((next: Location) => {
    locationRequest.current += 1;
    setLocating(false);
    setPickingLocation(false);
    setLocationMessage("");
    setLocation(next);
    setWeather(undefined);
    setLoading(true);
    setFailed(false);
    setSelected(undefined);
  }, []);

  function setTripEndpoint(endpoint: "origin" | "destination", point: Location) {
    if (endpoint === "origin") setTripOrigin(point);
    else setTripDestination(point);
    setTripDemo(false);
    setTripPicking(undefined);
  }

  function selectMapPoint(point: Location) {
    if (tripOpen && tripPicking) setTripEndpoint(tripPicking, point);
    else chooseLocation(point);
  }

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
    const pending = window.setTimeout(() => setAppliedRadius(radius), 350);
    return () => window.clearTimeout(pending);
  }, [radius]);

  useEffect(() => {
    if (!location) return;
    const controller = new AbortController();
    getWeather(location, appliedRadius, controller.signal).then(
      (data) => {
        if (!controller.signal.aborted) {
          setWeather(data);
          setResultRadius(appliedRadius);
          setFailed(false);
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
  }, [location, attempt, appliedRadius]);

  const events = useMemo(() => {
    const warnings = weather?.warnings.features.map((feature) => feature.properties) ?? [];
    const warningsById = new Set(warnings.map((warning) => warning.id));
    const hazards = weather?.hazards.hazards.filter((hazard) => !warningsById.has(hazard.id)) ?? [];
    return [...warnings, ...hazards];
  }, [weather]);
  const radiusMismatch = apiMode && (radius !== resultRadius || radius !== appliedRadius);
  const radiusPending = radiusMismatch && !failed;
  const features = useMemo(() => mapFeatures(
    radiusMismatch ? [] : events, showHazards, showWarnings, types,
  ), [radiusMismatch, events, showHazards, showWarnings, types]);
  const visibleIds = new Set(features.features.map((feature) => feature.properties?.id));
  const visibleEvents = events.filter((event) => visibleIds.has(event.id));
  const active = visibleEvents.find((event) => event.id === selected?.id);
  const observation = weather?.summary.current.observation;
  const forecasts = weather?.summary.forecast.forecasts ?? [];
  const nextForecast = forecasts[0];
  const featuredTemperature = observation?.temperatureC ?? (!observation ? nextForecast?.temperatureC : null);
  const riskAvailability = weather?.hazards.partial || weather?.hazards.stale
    ? weather.hazards.hazards.length ? "Forecast risk data may be incomplete or delayed." : "Forecast risk data is unavailable."
    : "";
  const warningAvailability = weather?.warnings.partial || weather?.warnings.stale
    ? weather.warnings.features.length ? "Official warnings may be incomplete or delayed." : "Official warnings are unavailable for this location."
    : "";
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
        <WeatherMap location={location} features={features} visibleIds={visibleIds} imagery={imagery.overlay}
          trip={tripOverlay} tripDemo={tripOpen && tripDemo}
          pickingLocation={pickingLocation || Boolean(tripOpen && tripPicking)} onLocation={selectMapPoint} onHazard={(id) => setSelected({ id, onMap: true })} />
        <div className="map-toolbar">
          <div className="location-caption">
            <MapPin size={19} />
            <div><strong>{pointLabel}{location?.name === "Sofia" && ", Bulgaria"}</strong>
              <span>{location ? `${location.latitude.toFixed(4)}°, ${location.longitude.toFixed(4)}°` : "Use your device or select a map point"}</span></div>
          </div>
          <div className="location-actions">
            <button aria-pressed={pickingLocation} onClick={() => {
              setSelected(undefined);
              setTripPicking(undefined);
              setPickingLocation(!pickingLocation);
            }}>{pickingLocation ? "Cancel selection" : "Pick map location"}</button>
            {location !== SOFIA && <button onClick={() => chooseLocation(SOFIA)}>{synthetic ? "Sofia demo" : "Sofia"}</button>}
            <button onClick={locate} disabled={locating}><LocateFixed size={17} />{locating ? "Locating…" : "Use my location"}</button>
          </div>
          {tripOpen && tripPicking && <p role="status" className="location-notice">Choose the trip {tripPicking} on the map.</p>}
          {pickingLocation && <p role="status" className="location-notice">Click anywhere on the map to select a location.</p>}
          {locationMessage && <p role="status" className="location-notice">{locationMessage}</p>}
        </div>
        <HazardLegend range={apiMode ? { km: radius, onChange: setRadius } : undefined} types={types} onType={(type) => setTypes((previous) => {
          const next = new Set(previous);
          if (next.has(type)) next.delete(type);
          else next.add(type);
          return next;
        })} showRisk={showHazards} onRisk={setShowHazards} showWarnings={showWarnings} onWarnings={setShowWarnings} />
        {active && selected?.onMap && <div className="map-event">
          <EventDetails event={active} onClose={() => setSelected(undefined)} />
        </div>}
      </section>

      <aside className="weather-sidebar" aria-label="Weather details">
        <div className="weather-section-picker" role="group" aria-label="Weather sections">
          {weatherSections.filter(([id]) => id !== "observations" || apiMode).map(([id, label]) => (
            <button key={id} type="button" aria-controls={`weather-section-${id}`}
              aria-expanded={openSection === id}
              onClick={() => {
                setTripPicking(undefined);
                setOpenSection((current) => current === id ? null : id);
              }}>{label}</button>
          ))}
        </div>
        <div className="weather-section-content" key={openSection}>
        <div id="weather-section-trip" hidden={!tripOpen}>
          {tripOpen && <TripPlanner origin={tripOrigin} destination={tripDestination}
            location={location} picking={tripPicking} pick={(endpoint) => {
              setPickingLocation(false);
              setSelected(undefined);
              setTripPicking((current) => current === endpoint ? undefined : endpoint);
            }} setEndpoint={setTripEndpoint} demo={tripDemo} departure={departure}
            setDeparture={setDeparture} loadDemo={() => {
              setTripOrigin(demoOrigin);
              setTripDestination(demoDestination);
              setDeparture(demoDeparture);
              setTripDemo(true);
              setTripPicking(undefined);
            }} clear={() => {
              setTripOrigin(undefined);
              setTripDestination(undefined);
              setTripPicking(undefined);
              setTripDemo(false);
              setDeparture("");
            }} />}
        </div>
        <section className="current-section" id="weather-section-overview" hidden={openSection !== "overview"}>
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

        <section className="sidebar-section" id="weather-section-forecast" hidden={openSection !== "forecast"}>
          <div className="section-title"><h2>Forecast</h2><CloudRain size={17} /></div>
          {forecasts.length ? <ul className="forecast-list">
            {forecasts.slice(0, 8).map((forecast) => <li key={forecast.validAt}>
              <strong>{displayTime(forecast.validAt)}</strong>
              {forecast.temperatureC != null && <span title="Temperature"><Thermometer size={15} /> {forecast.temperatureC} °C</span>}
              {forecast.windSpeedKmPerHour != null && <span title="Wind speed"><Wind size={15} /> {forecast.windSpeedKmPerHour} km/h</span>}
              <span title="Precipitation"><CloudRain size={15} /> {forecast.precipitationMmPerHour ?? "—"}{forecast.precipitationMmPerHour != null ? " mm/h" : ""}</span>
              <span title="Visibility"><Eye size={15} /> {forecast.visibilityM ?? "—"}{forecast.visibilityM != null ? " m" : ""}</span>
              {forecast.source.provider !== "Open-Meteo" &&
                <small className="forecast-source">{forecast.source.attribution}</small>}
            </li>)}
          </ul> : <p className="empty">No forecast to display.</p>}
        </section>

        <section className="sidebar-section" id="weather-section-warnings" hidden={openSection !== "warnings"}>
          <div className="section-title">
            <h2>Nearby hazards & warnings</h2><span className="count">{visibleEvents.length}</span>
          </div>
          {radiusPending && <p className="empty" role="status">Updating nearby hazards and warnings…</p>}
          {showWarnings && warningAvailability && <p className="empty" role="status">{warningAvailability}</p>}
          {showHazards && riskAvailability && <p className="empty" role="status">{riskAvailability}</p>}
          {weather && !radiusMismatch && !visibleEvents.length && ((!warningAvailability && showWarnings) || (!riskAvailability && showHazards) || (!showWarnings && !showHazards)) &&
            <p className="empty">No events to show with the selected filters.</p>}
          {active && !selected?.onMap && <EventDetails event={active} onClose={() => setSelected(undefined)} />}
          <ul className="event-list">
            {visibleEvents.map((event) => <li key={event.id}>
              <button className={event.id === selected?.id ? "event selected" : "event"}
                onClick={() => setSelected({ id: event.id, onMap: false })} aria-pressed={event.id === selected?.id}>
                <span className="event-icon" style={{ color: hazardLevels[event.severity as keyof typeof hazardLevels] }}>
                  <HazardIcon type={hazardDisplayType(event)} size={18} />
                </span>
                <span className="event-body"><strong>{hazardTypes[hazardDisplayType(event)]}</strong>
                  <small>{event.origin === "OFFICIAL" ? "Official warning" : "Forecast risk"} · {hazardTitle(event.severity)}</small></span>
                <ChevronRight size={16} className="event-arrow" />
              </button>
            </li>)}
          </ul>
        </section>
        <div id="weather-section-imagery" hidden={openSection !== "imagery"}>
          {openSection === "imagery" && <ImageryControls imagery={imagery} />}
        </div>
        {apiMode && <div id="weather-section-observations" hidden={openSection !== "observations"}>
          {openSection === "observations" && <SatelliteObservations location={location} />}
        </div>}
        <section className="sidebar-section" id="weather-section-credits" hidden={openSection !== "credits"}>
          <h2>Data credits</h2>
          <ul className="weather-credits">
            {apiMode && <li>Weather forecasts and model data © <a href="https://open-meteo.com/" target="_blank" rel="noreferrer">Open-Meteo</a></li>}
            {observation && <li>{observation.source.attribution}</li>}
            {weather?.warnings.features.some(({ properties }) => properties.source.provider === "MeteoAlarm")
              && <li>Official warnings © <a href="https://meteoalarm.org/en/" target="_blank" rel="noreferrer">EUMETNET – MeteoAlarm</a></li>}
            {apiMode && <li>Satellite observations © <a href="https://browser.stac.dataspace.copernicus.eu/" target="_blank" rel="noreferrer">Copernicus Sentinel</a></li>}
            {!apiMode && !observation && <li>StormWatch sample data</li>}
          </ul>
        </section>
        </div>
      </aside>
    </main>
  </div>;
}

function EventDetails({ event, onClose }: { event: Hazard; onClose: () => void }) {
  const warningUrl = warningSourceLink(event);
  const title = hazardTypes[hazardDisplayType(event)];
  return <article className="event-details" aria-label={title}>
    <div className="section-title"><h3>{title}</h3><button className="icon-button" aria-label="Close event details" onClick={onClose}><X size={17}/></button></div>
    <dl>
      <div><dt>Product</dt><dd>{event.origin === "OFFICIAL" ? "Official warning" : "Forecast risk"}</dd></div>
      <div><dt>Status</dt><dd>{hazardTitle(event.status)}</dd></div>
      <div><dt>Risk</dt><dd>{hazardTitle(event.severity)}</dd></div>
      {event.origin === "OFFICIAL" && event.issuedAt && <div><dt>Issued</dt><dd>{displayEventTime(event.issuedAt)}</dd></div>}
      <div><dt>Starts</dt><dd>{displayEventTime(event.startsAt)}</dd></div>
      {event.endsAt && <div><dt>Ends</dt><dd>{displayEventTime(event.endsAt)}</dd></div>}
      {event.issuer && <div><dt>Issuer</dt><dd>{event.issuer}</dd></div>}
      {event.authoritySeverity && <div><dt>Authority level</dt><dd>{event.authoritySeverity}</dd></div>}
      <div><dt>Source</dt><dd>{warningUrl
        ? <a href={warningUrl} target="_blank" rel="noreferrer">{event.source.attribution}</a>
        : event.source.attribution}</dd></div>
    </dl>
    {event.description && <p>{event.description}</p>}
  </article>;
}

function warningSourceLink(event: Hazard): string | undefined {
  if (event.origin !== "OFFICIAL" || event.source.provider !== "MeteoAlarm") return;
  const fallback = "https://meteoalarm.org/en/";
  try {
    const url = new URL(event.source.sourceUrl ?? fallback);
    if (url.protocol === "https:" && (url.hostname === "meteoalarm.org" || url.hostname.endsWith(".meteoalarm.org"))) return url.href;
  } catch {
    return fallback;
  }
  return fallback;
}

const root = document.getElementById("root");
if (!root) throw new Error("Missing application root");
createRoot(root).render(<Dashboard />);
