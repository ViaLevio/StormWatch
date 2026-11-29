import { useEffect, useRef, useState } from "react";
import { waitForNotification } from "./notification";
import { evaluateRisk, riskRank, type RiskEntries } from "./monitoring";
import { displayEventTime, hazardDisplayType, hazardTitle, hazardTypes, readApiRisk, type Hazard, type Location } from "./weather";

const storageKey = "stormwatch.weather-monitoring.v1";
const checkInterval = 5 * 60 * 1000;
type Area = { id: string; point: Location; radius: number };
type Settings = { enabled: boolean; areas: Area[] };
const defaults: Settings = { enabled: false, areas: [] };

function loadSettings(): Settings {
  try {
    const saved = JSON.parse(localStorage.getItem(storageKey) ?? "null") as Settings | null;
    if (saved && typeof saved.enabled === "boolean" && Array.isArray(saved.areas)) return saved;
  } catch {
    // Monitoring can still run for this session.
  }
  return defaults;
}

function showNotification(body: string, tag?: string) {
  if (typeof Notification === "undefined" || Notification.permission !== "granted") return;
  try {
    return new Notification("StormWatch", { body, tag });
  } catch {
    return;
  }
}

function areaLabel(point: Location) {
  return point.name || `${point.latitude.toFixed(3)}°, ${point.longitude.toFixed(3)}°`;
}

export function WeatherMonitoring({ visible, selected, radius, device }: {
  visible: boolean; selected: Location | null; radius: number; device?: Location;
}) {
  const [settings, setSettings] = useState(loadSettings);
  const [position, setPosition] = useState<{ point: Location; updated: number }>();
  const [locationStatus, setLocationStatus] = useState("");
  const [testStatus, setTestStatus] = useState("");
  const [testing, setTesting] = useState(false);
  const [message, setMessage] = useState("");
  const notified = useRef(new Map<string, number>());

  useEffect(() => {
    try {
      localStorage.setItem(storageKey, JSON.stringify(settings));
    } catch {
      // Settings remain available until the page is closed.
    }
  }, [settings]);

  useEffect(() => {
    if (!settings.enabled || !navigator.geolocation) return;
    const watch = navigator.geolocation.watchPosition(
      ({ coords, timestamp }) => {
        setLocationStatus("");
        setPosition({
          point: {
            latitude: Math.round(coords.latitude * 100) / 100,
            longitude: Math.round(coords.longitude * 100) / 100,
            name: "Your location",
          },
          updated: timestamp,
        });
      },
      () => setLocationStatus("Current location is unavailable. You can monitor a map selection."),
      { timeout: 10000, maximumAge: 60000 },
    );
    return () => navigator.geolocation.clearWatch(watch);
  }, [settings.enabled]);

  const current = position?.point ?? device;
  const currentAvailable = current && !locationStatus;
  const maxFixed = currentAvailable || (!locationStatus && navigator.geolocation) ? 2 : 3;
  const fixedAreas = settings.areas.slice(0, maxFixed);
  const places = [...settings.areas.map(({ point }) => point), ...(currentAvailable && current ? [current] : [])];
  const canAdd = selected && settings.areas.length < maxFixed && !places.some((point) =>
    Math.abs(point.latitude - selected.latitude) < 0.005 &&
    Math.abs(point.longitude - selected.longitude) < 0.005
  );

  function report(label: string, hazard: Hazard) {
    const type = hazardTypes[hazardDisplayType(hazard)];
    const source = hazard.origin === "OFFICIAL" ? "Official warning" : "Forecast risk";
    const text = `${type} near ${label} · ${source} · ${displayEventTime(hazard.startsAt)} · ${hazard.source.provider}`;
    const key = `${hazard.origin}:${hazard.id}:${hazard.severity}`;
    const now = Date.now();
    for (const [id, expires] of notified.current) {
      if (expires <= now) notified.current.delete(id);
    }
    if (notified.current.has(key)) return;
    notified.current.set(key, Math.max(now + checkInterval, Date.parse(hazard.endsAt ?? "") || now + 86400000));
    setMessage(text);
    showNotification(text, `stormwatch:${hazard.origin}:${hazard.id}`);
  }

  async function testNotification() {
    setTesting(true);
    setTestStatus("Waiting for the browser to report whether it displayed the notification…");
    try {
      if (typeof Notification === "undefined") {
        setTestStatus("This browser does not support notifications for this page.");
        return;
      }
      const permission = Notification.permission === "default"
        ? await Notification.requestPermission() : Notification.permission;
      if (permission !== "granted") {
        setTestStatus("Allow notifications for this site in your browser settings, then try again.");
        return;
      }
      const notification = showNotification("Test notification only. No weather hazard was detected by this test.");
      const result = notification ? await waitForNotification(notification) : "error";
      switch (result) {
        case "shown":
          setTestStatus("The browser reported showing the notification. If you saw no banner, check system notification permissions for this browser, banner style, and Focus or Do Not Disturb.");
          break;
        case "error":
          setTestStatus("The browser could not display the notification. Check site permissions or try another desktop browser.");
          break;
        case "unconfirmed":
          setTestStatus("The browser did not confirm display. Check notification permissions for this site and browser, then retry.");
          break;
      }
    } catch {
      setTestStatus("This browser could not show the test notification.");
    } finally {
      setTesting(false);
    }
  }

  return <section className="sidebar-section monitoring" id="weather-section-monitoring" hidden={!visible}>
    <div className="section-title"><h2>Weather monitoring</h2></div>
    <p className="empty">StormWatch checks these areas for hazards while this page is open.</p>
    <label><input type="checkbox" checked={settings.enabled} onChange={(event) => {
      setMessage("");
      setSettings({ ...settings, enabled: event.target.checked });
    }} /> Monitor weather</label>
    {settings.enabled && <>
      <button type="button" className="text-button" disabled={testing} onClick={() => void testNotification()}>
        Send test notification
      </button>
      {testStatus && <p className="empty" role="status">{testStatus}</p>}
      {message && <p className="availability" role="status">{message}</p>}
      <ul className="monitoring-areas">
        {currentAvailable && current && <MonitoredArea key="current" point={current} radius={radius}
          locationUpdated={position?.updated} report={report} />}
        {fixedAreas.map(({ id, point, radius: areaRadius }) => (
          <MonitoredArea key={id} point={point} radius={areaRadius} report={report}
            remove={() => setSettings({ ...settings, areas: settings.areas.filter((area) => area.id !== id) })} />
        ))}
      </ul>
      {locationStatus && <p className="empty">{locationStatus}</p>}
      {settings.areas.slice(maxFixed).map(({ id, point }) => <div key={id} className="section-title">
        <small>{areaLabel(point)} is paused while your current location is monitored.</small>
        <button type="button" className="text-button" onClick={() =>
          setSettings({ ...settings, areas: settings.areas.filter((area) => area.id !== id) })}>Remove</button>
      </div>)}
      <button className="text-button" type="button" disabled={!canAdd} onClick={() => {
        if (selected && canAdd) setSettings({
          ...settings, areas: [...settings.areas, { id: crypto.randomUUID(), point: selected, radius }],
        });
      }}>Monitor selected map location</button>
    </>}
  </section>;
}

function MonitoredArea({ point, radius, locationUpdated, report, remove }: {
  point: Location; radius: number; locationUpdated?: number;
  report: (label: string, hazard: Hazard) => void; remove?: () => void;
}) {
  const { latitude, longitude } = point;
  const label = areaLabel(point);
  const reportRef = useRef(report);
  useEffect(() => { reportRef.current = report; }, [report]);
  const [result, setResult] = useState<{ entries: RiskEntries; delayed: boolean }>();
  const locationKey = `${latitude}:${longitude}:${radius}`;
  const [resultKey, setResultKey] = useState(locationKey);
  const shown = resultKey === locationKey ? result : undefined;
  const events = Object.values(shown?.entries ?? {}).map(({ hazard }) => hazard)
    .sort((a, b) => riskRank(b) - riskRank(a));

  useEffect(() => {
    const controller = new AbortController();
    let nextCheck: number | undefined;
    let official: RiskEntries = {};
    let forecast: RiskEntries = {};
    async function check() {
      try {
        const signal = AbortSignal.any([controller.signal, AbortSignal.timeout(30000)]);
        const { hazards, warnings } = await readApiRisk({ latitude, longitude }, radius, signal);
        if (controller.signal.aborted) return;
        const now = Date.now();
        const officialResult = evaluateRisk(official, {
          ...warnings, hazards: warnings.features.map(({ properties }) => properties),
        }, now);
        const forecastResult = evaluateRisk(forecast, {
          ...hazards, hazards: hazards.hazards.filter(({ origin }) => origin === "APP_GENERATED"),
        }, now);
        official = officialResult.entries;
        forecast = forecastResult.entries;
        setResultKey(locationKey);
        setResult({
          entries: {
            ...official,
            ...Object.fromEntries(Object.entries(forecast).map(([key, value]) => [`forecast:${key}`, value])),
          },
          delayed: !!(hazards.partial || hazards.stale || warnings.partial || warnings.stale),
        });
        [...officialResult.escalations, ...forecastResult.escalations].forEach((hazard) => reportRef.current(label, hazard));
      } finally {
        if (!controller.signal.aborted) nextCheck = window.setTimeout(check, checkInterval);
      }
    }
    void check();
    return () => {
      controller.abort();
      window.clearTimeout(nextCheck);
    };
  }, [latitude, longitude, radius, label, locationKey]);

  return <li>
    <div className="section-title"><strong>{label} · {radius} km</strong>
      {remove && <button type="button" className="text-button" onClick={remove} aria-label={`Remove ${label}`}>Remove</button>}
    </div>
    {locationUpdated !== undefined && <small>Location updated {displayEventTime(new Date(locationUpdated).toISOString())}</small>}
    <p>{shown ? events.length ? hazardTitle(events[0].severity) : shown.delayed ? "Risk unavailable" : "No active hazards" : "Checking risk…"}</p>
    {shown?.delayed && <small>Some hazard feeds are delayed or unavailable.</small>}
    {events.map((hazard) => <small key={`${hazard.origin}:${hazard.id}`}>
      {hazardTypes[hazardDisplayType(hazard)]} · {hazardTitle(hazard.severity)} · {hazard.origin === "OFFICIAL" ? "Official warning" : "Forecast risk"}
    </small>)}
  </li>;
}
