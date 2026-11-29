import { LocateFixed, Minus, Plus } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import type { FeatureCollection } from "geojson";
import { googleTileUrl } from "./googleTiles";
import { hazardLevels, type Location } from "./weather";
import type { WeatherMapProps } from "./WeatherMap";

const regionCenter = { lat: 42.75, lng: 25.3 };
const locationZoom = 9;
const regionZoom = 6;
const authEvent = "stormwatch-google-map-auth-failure";
const callback = "stormwatchGoogleMapReady";
const page = window as Window & {
  stormwatchGoogleMapReady?: () => void;
  gm_authFailure?: () => void;
};

let api: Promise<void> | undefined;

function loadGoogleMaps(key: string): Promise<void> {
  api ??= new Promise<void>((resolve, reject) => {
    const script = document.createElement("script");
    const finish = (error?: Error) => {
      window.clearTimeout(timeout);
      window.removeEventListener(authEvent, failed);
      delete page[callback];
      if (error) {
        script.remove();
        reject(error);
      } else {
        resolve();
      }
    };
    const failed = () => finish(new Error("Google Maps could not load"));
    const timeout = window.setTimeout(failed, 10000);
    const url = new URL("https://maps.googleapis.com/maps/api/js");
    url.search = new URLSearchParams({ key, callback, loading: "async", v: "quarterly" }).toString();
    page[callback] = () => finish();
    page.gm_authFailure = () => window.dispatchEvent(new Event(authEvent));
    window.addEventListener(authEvent, failed, { once: true });
    script.async = true;
    script.onerror = failed;
    script.src = url.toString();
    document.head.appendChild(script);
  });
  return api;
}

function point(location: Location): google.maps.LatLngLiteral {
  return { lat: location.latitude, lng: location.longitude };
}

function weatherFeatures(collection: FeatureCollection): FeatureCollection {
  const features = collection.features.flatMap((feature) => {
    const geometry = feature.geometry;
    if (feature.properties?.origin !== "APP_GENERATED" ||
        (geometry.type !== "Polygon" && geometry.type !== "MultiPolygon")) return [feature];
    const coordinates = geometry.type === "Polygon" ? geometry.coordinates : geometry.coordinates.flat();
    return [feature, {
      type: "Feature" as const,
      geometry: { type: "MultiLineString" as const, coordinates },
      properties: { ...feature.properties, boundary: true },
    }];
  });
  return { type: "FeatureCollection", features };
}

function zoneStyle(feature: google.maps.Data.Feature): google.maps.Data.StyleOptions {
  const trip = feature.getProperty("trip");
  if (trip) {
    const color = String(feature.getProperty("color"));
    const active = feature.getProperty("active") === true;
    if (trip === "hotspot") {
      const accidents = Number(feature.getProperty("accidents") ?? 5);
      return { clickable: false, zIndex: 12, icon: { path: google.maps.SymbolPath.CIRCLE, fillColor: color,
        fillOpacity: 0.85, strokeColor: "#fff", strokeWeight: 2, scale: Math.min(14, 6 + (accidents - 5) * 8 / 45) } };
    }
    return { clickable: false, zIndex: trip === "pin" ? 13 : active ? 11 : 10, strokeColor: color,
      strokeWeight: active ? 5 : 3,
      icon: { path: google.maps.SymbolPath.CIRCLE, fillColor: color, fillOpacity: 1,
        strokeColor: "#fff", strokeWeight: 2, scale: 9 },
    };
  }
  const color = hazardLevels[feature.getProperty("severity") as keyof typeof hazardLevels] ?? "#70849e";
  const zIndex = Number(feature.getProperty("rank") ?? 0);
  if (feature.getProperty("boundary")) {
    return { clickable: false, strokeOpacity: 0, zIndex, icons: [{
      icon: { path: "M 0,-1 0,1", strokeColor: color, strokeOpacity: 1, strokeWeight: 2, scale: 2 },
      repeat: "9px",
    }] };
  }
  return {
    fillColor: color, fillOpacity: 0.25, strokeColor: color, strokeWeight: 2, zIndex,
    strokeOpacity: feature.getProperty("origin") === "OFFICIAL" ? 1 : 0,
    icon: { path: google.maps.SymbolPath.CIRCLE, fillColor: color, fillOpacity: 1,
      strokeColor: "#fff", strokeWeight: 2, scale: 7 },
  };
}

export function GoogleWeatherMap({ apiKey, onUnavailable, ...props }: WeatherMapProps & {
  apiKey: string;
  onUnavailable: () => void;
}) {
  const element = useRef<HTMLDivElement>(null);
  const latest = useRef(props);
  latest.current = props;
  const marker = useRef<google.maps.Marker | null>(null);
  const [map, setMap] = useState<google.maps.Map>();

  useEffect(() => {
    const container = element.current;
    if (!container) return;
    let cancelled = false;
    const listeners: google.maps.MapsEventListener[] = [];
    const unavailable = () => { if (!cancelled) onUnavailable(); };
    window.addEventListener(authEvent, unavailable);
    loadGoogleMaps(apiKey).then(() => {
      if (cancelled) return;
      const location = latest.current.location;
      const instance = new google.maps.Map(container, {
        center: location ? point(location) : regionCenter,
        zoom: location ? locationZoom : regionZoom,
        maxZoom: 16,
        disableDefaultUI: true,
        clickableIcons: false,
      });
      marker.current = new google.maps.Marker({
        clickable: false, title: "Selected location",
        icon: { path: google.maps.SymbolPath.CIRCLE, fillColor: "#2776dc", fillOpacity: 1,
          strokeColor: "#fff", strokeWeight: 2, scale: 7 },
      });
      listeners.push(instance.data.addListener("click", (event: google.maps.Data.MouseEvent) => {
        const id = event.feature.getProperty("id");
        if (typeof id === "string" && latest.current.visibleIds.has(id)) latest.current.onHazard(id);
      }));
      listeners.push(instance.addListener("click", (event: google.maps.MapMouseEvent) => {
        if (!event.latLng) return;
        latest.current.onLocation({
          latitude: Number(event.latLng.lat().toFixed(5)),
          longitude: Number(event.latLng.lng().toFixed(5)),
        });
      }));
      setMap(instance);
    }).catch(unavailable);
    return () => {
      cancelled = true;
      window.removeEventListener(authEvent, unavailable);
      listeners.forEach((listener) => listener.remove());
      marker.current?.setMap(null);
      container.replaceChildren();
    };
  }, [apiKey, onUnavailable]);

  useEffect(() => {
    map?.data.setStyle((feature) => {
      const style = zoneStyle(feature);
      return props.pickingLocation ? { ...style, clickable: false } : style;
    });
  }, [map, props.pickingLocation]);

  useEffect(() => {
    if (!map) return;
    const features = map.data.addGeoJson(weatherFeatures(props.features));
    return () => features.forEach((feature) => map.data.remove(feature));
  }, [map, props.features]);

  useEffect(() => {
    if (!map || !props.trip) return;
    const features = map.data.addGeoJson(props.trip);
    return () => features.forEach((feature) => map.data.remove(feature));
  }, [map, props.trip]);

  useEffect(() => {
    if (props.tripBounds) map?.fitBounds(props.tripBounds, 50);
  }, [map, props.tripBounds]);

  useEffect(() => {
    if (!map || !props.location) return;
    const center = point(props.location);
    marker.current?.setPosition(center);
    marker.current?.setMap(map);
    map.panTo(center);
    map.setZoom(Math.max(locationZoom, map.getZoom() ?? locationZoom));
  }, [map, props.location]);

  useEffect(() => {
    const frame = props.imagery;
    if (!map || !frame) return;
    if (frame.maxZoom !== undefined) {
      map.setOptions({ maxZoom: frame.maxZoom });
      if ((map.getZoom() ?? 0) > frame.maxZoom) map.setZoom(frame.maxZoom);
    }
    const tiles = new google.maps.ImageMapType({
      getTileUrl: (tile, zoom) => googleTileUrl(frame, tile, zoom),
      tileSize: new google.maps.Size(256, 256),
      maxZoom: frame.maxZoom,
      opacity: 0.68,
    });
    map.overlayMapTypes.push(tiles);
    return () => {
      if (frame.maxZoom !== undefined) map.setOptions({ maxZoom: 16 });
      const index = map.overlayMapTypes.getArray().indexOf(tiles);
      if (index >= 0) map.overlayMapTypes.removeAt(index);
    };
  }, [map, props.imagery]);

  return <>
    <div ref={element} className="map-canvas" aria-label="Interactive Google weather map" />
    {!map && <div className="map-message" role="status">Loading Google Maps…</div>}
    {map && props.imagery && <div className="imagery-attribution">{props.imagery.attribution}</div>}
    <div className="map-controls" aria-label="Map controls">
      <button title="Zoom in" aria-label="Zoom in" disabled={!map} onClick={() => map?.setZoom((map.getZoom() ?? regionZoom) + 1)}><Plus size={19}/></button>
      <button title="Zoom out" aria-label="Zoom out" disabled={!map} onClick={() => map?.setZoom((map.getZoom() ?? regionZoom) - 1)}><Minus size={19}/></button>
      <button title="Center map" aria-label="Center map" disabled={!map} onClick={() => {
        map?.panTo(props.location ? point(props.location) : regionCenter);
        map?.setZoom(props.location ? locationZoom : regionZoom);
      }}><LocateFixed size={18}/></button>
    </div>
  </>;
}
