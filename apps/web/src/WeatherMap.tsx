import {
  Map, Marker, AttributionControl, setWorkerUrl, type ExpressionSpecification,
  type GeoJSONSource, type MapSourceDataEvent,
} from "maplibre-gl";
import { Minus, Plus, LocateFixed } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import type { FeatureCollection } from "geojson";
import "maplibre-gl/dist/maplibre-gl.css";
import workerUrl from "maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url";
import { GoogleWeatherMap } from "./GoogleWeatherMap";
import type { RasterOverlay } from "./imagery";
import { hazardLevels, selectMapHazard, type Location } from "./weather";

setWorkerUrl(workerUrl);

const CAMERA_ZOOM = 9;
const REGION_CENTER: [number, number] = [25.3, 42.75];

export interface WeatherMapProps {
  location: Location | null;
  features: FeatureCollection;
  visibleIds: ReadonlySet<string>;
  pickingLocation: boolean;
  trip?: FeatureCollection;
  tripBounds?: { west: number; south: number; east: number; north: number };
  imagery?: RasterOverlay;
  onLocation: (location: Location) => void;
  onHazard: (id: string) => void;
}

export function WeatherMap(props: WeatherMapProps) {
  const [googleUnavailable, setGoogleUnavailable] = useState(false);
  const handleGoogleUnavailable = useCallback(() => setGoogleUnavailable(true), []);
  const apiKey = import.meta.env.VITE_GOOGLE_MAPS_API_KEY?.trim();
  if (apiKey && !googleUnavailable) {
    return <GoogleWeatherMap {...props} apiKey={apiKey} onUnavailable={handleGoogleUnavailable} />;
  }
  return <OpenWeatherMap {...props} googleUnavailable={googleUnavailable} />;
}

function OpenWeatherMap(props: WeatherMapProps & { googleUnavailable: boolean }) {
  const element = useRef<HTMLDivElement>(null);
  const map = useRef<Map | null>(null);
  const marker = useRef<Marker | null>(null);
  const latest = useRef(props);
  latest.current = props;
  const [message, setMessage] = useState("");
  const [styleRevision, setStyleRevision] = useState(0);
  const [failedImagery, setFailedImagery] = useState<RasterOverlay>();
  const imageryRevision = useRef(0);

  useEffect(() => {
    if (!element.current) return;
    let instance: Map;
    try {
      instance = new Map({
        container: element.current, center: REGION_CENTER, zoom: 6,
        style: "https://tiles.openfreemap.org/styles/positron", attributionControl: false,
        maxZoom: 16,
      });
    } catch {
      setMessage("The interactive map requires WebGL.");
      return;
    }
    map.current = instance;
    instance.addControl(new AttributionControl({ compact: true }), "bottom-right");
    const dot = document.createElement("div");
    dot.className = "map-marker";
    marker.current = new Marker({ element: dot });
    let mapLoaded = false;
    const fallbackTimer = window.setTimeout(() => {
      if (!mapLoaded) {
        setMessage("Basemap unavailable. Weather overlays are still visible.");
        instance.setStyle({
          version: 8, sources: {},
          layers: [{ id: "fallback", type: "background", paint: { "background-color": "#d9e4dd" } }],
        });
      }
    }, 6500);
    instance.on("style.load", () => {
      mapLoaded = true;
      instance.addSource("weather", { type: "geojson", data: latest.current.features });
      const color: ExpressionSpecification = [
        "match", ["get", "severity"], "MODERATE", hazardLevels.MODERATE,
        "HIGH", hazardLevels.HIGH, "CRITICAL", hazardLevels.CRITICAL, "#70849e",
      ];
      instance.addLayer({ id: "weather-fill", type: "fill", source: "weather", paint: {
        "fill-color": color, "fill-opacity": 0.25,
      }, layout: { "fill-sort-key": ["get", "rank"] } });
      instance.addLayer({
        id: "weather-risk-line", type: "line", source: "weather",
        filter: ["==", ["get", "origin"], "APP_GENERATED"],
        paint: { "line-color": color, "line-width": 2, "line-dasharray": [2, 2] },
      });
      instance.addLayer({
        id: "weather-warning-line", type: "line", source: "weather",
        filter: ["==", ["get", "origin"], "OFFICIAL"],
        paint: { "line-color": color, "line-width": 2 },
      });
      instance.addLayer({ id: "weather-points", type: "circle", source: "weather",
        filter: ["==", ["geometry-type"], "Point"],
        paint: { "circle-color": color, "circle-radius": 7, "circle-stroke-width": 2, "circle-stroke-color": "#fff" },
      });
      instance.addSource("trip", { type: "geojson", data: latest.current.trip ?? { type: "FeatureCollection", features: [] } });
      instance.addLayer({ id: "trip-routes", type: "line", source: "trip",
        filter: ["==", ["get", "trip"], "route"],
        paint: { "line-color": ["get", "color"], "line-width": ["case", ["==", ["get", "active"], true], 5, 3] },
      });
      instance.addLayer({ id: "trip-hotspots", type: "circle", source: "trip",
        filter: ["==", ["get", "trip"], "hotspot"],
        paint: { "circle-color": ["get", "color"], "circle-opacity": 0.85, "circle-stroke-width": 2, "circle-stroke-color": "#fff",
          "circle-radius": ["interpolate", ["linear"], ["get", "accidents"], 5, 6, 50, 14] },
      });
      instance.addLayer({ id: "trip-pins", type: "circle", source: "trip",
        filter: ["==", ["get", "trip"], "pin"],
        paint: { "circle-color": ["get", "color"], "circle-radius": 9, "circle-stroke-width": 2, "circle-stroke-color": "#fff" },
      });
      setStyleRevision((version) => version + 1);
    });
    instance.on("click", (event) => {
      const id = !latest.current.pickingLocation && instance.getLayer("weather-fill") && selectMapHazard(
        instance.queryRenderedFeatures(event.point, {
          layers: ["weather-points", "weather-warning-line", "weather-risk-line", "weather-fill"],
        }).map((feature) => feature.properties),
        latest.current.visibleIds,
      );
      if (id) {
        latest.current.onHazard(id);
      } else {
        const point = event.lngLat.wrap();
        latest.current.onLocation({ latitude: Number(point.lat.toFixed(5)), longitude: Number(point.lng.toFixed(5)) });
      }
    });

    return () => {
      window.clearTimeout(fallbackTimer);
      marker.current?.remove();
      instance.remove();
      map.current = null;
    };
  }, []);

  useEffect(() => {
    (map.current?.getSource("weather") as GeoJSONSource | undefined)?.setData(props.features);
  }, [props.features]);

  useEffect(() => {
    (map.current?.getSource("trip") as GeoJSONSource | undefined)?.setData(
      props.trip ?? { type: "FeatureCollection", features: [] },
    );
  }, [props.trip, styleRevision]);

  useEffect(() => {
    const bounds = props.tripBounds;
    if (bounds && styleRevision) map.current?.fitBounds([[bounds.west, bounds.south], [bounds.east, bounds.north]], { padding: 50, duration: 400, maxZoom: 13 });
  }, [props.tripBounds, styleRevision]);

  useEffect(() => {
    const instance = map.current;
    const frame = props.imagery;
    if (!instance || !frame || !styleRevision || !instance.getLayer("weather-fill")) return;
    const id = `weather-imagery-${++imageryRevision.current}`;
    let tileLoaded = false;
    setFailedImagery(undefined);
    const showUnavailable = () => { if (!tileLoaded) setFailedImagery(frame); };
    const timer = window.setTimeout(showUnavailable, 8000);
    const tileReady = (event: MapSourceDataEvent) => {
      if (event.sourceId === id && event.coord) {
        tileLoaded = true;
        window.clearTimeout(timer);
        setFailedImagery(undefined);
      }
    };
    const tileFailed = (event: object) => {
      if ("sourceId" in event && event.sourceId === id) showUnavailable();
    };
    instance.on("error", tileFailed);
    instance.on("sourcedata", tileReady);
    instance.addSource(id, { type: "raster", tiles: [frame.url], bounds: frame.bounds, tileSize: 256, maxzoom: frame.maxZoom });
    instance.addLayer(
      { id, type: "raster", source: id, paint: { "raster-opacity": 0.68, "raster-fade-duration": 0 } },
      "weather-fill",
    );

    return () => {
      window.clearTimeout(timer);
      instance.off("error", tileFailed);
      instance.off("sourcedata", tileReady);
      if (map.current !== instance) return;
      if (instance.getLayer(id)) instance.removeLayer(id);
      if (instance.getSource(id)) instance.removeSource(id);
    };
  }, [props.imagery, styleRevision]);

  useEffect(() => {
    if (!props.location || !map.current) return;
    const center: [number, number] = [props.location.longitude, props.location.latitude];
    marker.current?.setLngLat(center).addTo(map.current);
    map.current.easeTo({
      center, zoom: Math.max(CAMERA_ZOOM, map.current.getZoom()), duration: 420, essential: false,
    });
  }, [props.location]);

  return <>
    <div ref={element} className="map-canvas" aria-label="Interactive weather map" />
    {(message || props.googleUnavailable) && <div className="map-message" role="status">
      {message || "Google Maps could not load. Showing OpenFreeMap."}
    </div>}
    {props.imagery && <div className="imagery-attribution">{props.imagery.attribution}</div>}
    {failedImagery === props.imagery && props.imagery &&
      <div className="map-message" role="status">Imagery tiles are unavailable for this frame.</div>}
    <div className="map-controls" aria-label="Map controls">
      <button title="Zoom in" aria-label="Zoom in" onClick={() => map.current?.zoomIn()}><Plus size={19}/></button>
      <button title="Zoom out" aria-label="Zoom out" onClick={() => map.current?.zoomOut()}><Minus size={19}/></button>
      <button title="Center map" aria-label="Center map" onClick={() => map.current?.easeTo({
        center: props.location ? [props.location.longitude, props.location.latitude] : REGION_CENTER,
        zoom: props.location ? CAMERA_ZOOM : 6,
      })}><LocateFixed size={18}/></button>
    </div>
  </>;
}
