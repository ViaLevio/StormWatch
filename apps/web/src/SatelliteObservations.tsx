import { useEffect, useState } from "react";
import { Satellite } from "lucide-react";
import type { Location } from "./weather";

interface Scene {
  id: string;
  capturedAt: string;
  sceneCloudCover: number | null;
  thumbnailUrl: string | null;
}

interface Observations {
  latest: Scene | null;
  clearest: Scene | null;
}

type Result = { location: Location; observations: Observations | null };

const captureTime = new Intl.DateTimeFormat(undefined, {
  dateStyle: "medium",
  timeStyle: "short",
  timeZone: "UTC",
});

function ScenePreview({ title, scene, location }: { title: string; scene: Scene; location: Location }) {
  const [imageFailed, setImageFailed] = useState(false);
  const [zoom, setZoom] = useState(100);
  const [imageReady, setImageReady] = useState(false);
  const [detailRequested, setDetailRequested] = useState(false);
  const [detail, setDetail] = useState<{ url?: string; error?: string }>();

  useEffect(() => {
    if (!detailRequested) return;
    const controller = new AbortController();
    const query = new URLSearchParams({
      latitude: String(location.latitude),
      longitude: String(location.longitude),
      capturedAt: scene.capturedAt,
    });
    let objectUrl: string | undefined;

    async function load() {
      try {
        const response = await fetch(`/api/v1/weather/satellite-detail?${query}`, { signal: controller.signal });
        if (!response.ok) {
          const problem = await response.json();
          if (!controller.signal.aborted) setDetail({
            error: problem.code === "SATELLITE_DETAIL_DISABLED"
              ? "Detailed images require Sentinel Hub credentials on the server."
              : "Detailed image unavailable for this capture.",
          });
          return;
        }
        const image = await response.blob();
        if (controller.signal.aborted) return;
        if (image.type !== "image/png" || image.size === 0) throw new Error("Invalid detail image");
        objectUrl = URL.createObjectURL(image);
        setDetail({ url: objectUrl });
      } catch {
        if (!controller.signal.aborted) setDetail({ error: "Detailed image unavailable for this capture." });
      }
    }

    void load();
    return () => {
      controller.abort();
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [detailRequested, location, scene.capturedAt]);
  return <figure className="satellite-scene">
    {scene.thumbnailUrl && !imageFailed ? <>
      <div className="satellite-viewport" role="region" aria-label={`${title} image`}
        tabIndex={zoom > 100 ? 0 : undefined}>
        <img src={scene.thumbnailUrl} alt="Sentinel-2 preview of the full satellite scene"
          style={{ width: `${zoom}%` }} loading="lazy" referrerPolicy="no-referrer"
          onLoad={() => setImageReady(true)} onError={() => setImageFailed(true)} />
      </div>
      {imageReady && <div className="satellite-zoom" role="group" aria-label={`${title} zoom`}>
        <button type="button" aria-label="Zoom out satellite image" disabled={zoom === 100}
          onClick={() => setZoom((value) => Math.max(100, value - 50))}>−</button>
        <button type="button" aria-label="Reset satellite image zoom" disabled={zoom === 100}
          onClick={() => setZoom(100)}>{zoom}%</button>
        <button type="button" aria-label="Zoom in satellite image" disabled={zoom === 300}
          onClick={() => setZoom((value) => Math.min(300, value + 50))}>+</button>
      </div>}
    </> : <p className="empty">Scene preview unavailable.</p>}
    <figcaption>
      <strong>{title}</strong>
      <time dateTime={scene.capturedAt}>{captureTime.format(new Date(scene.capturedAt))} UTC</time>
      <span>Scene cloud cover {scene.sceneCloudCover === null ? "unavailable" : `${scene.sceneCloudCover}%`}</span>
    </figcaption>
    <div className="satellite-zoom">
      <button type="button" aria-expanded={detailRequested} onClick={() => {
        setDetail(undefined);
        setDetailRequested(!detailRequested);
      }}>{detailRequested ? "Hide detailed image" : "View detailed image"}</button>
    </div>
    {detailRequested && !detail && <p className="empty" role="status">Loading Sentinel-2 detail…</p>}
    {detailRequested && detail?.error && <p className="empty" role="status">{detail.error}</p>}
    {detailRequested && detail?.url && <div className="satellite-viewport">
      <img src={detail.url} width="512" height="512" style={{ width: "100%" }}
        alt="Detailed Sentinel-2 true-color image around the selected point" />
    </div>}
  </figure>;
}

export function SatelliteObservations({ location }: { location: Location | null }) {
  const [result, setResult] = useState<Result>();
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    if (!location) return;
    const controller = new AbortController();
    const query = new URLSearchParams({
      latitude: String(location.latitude),
      longitude: String(location.longitude),
    });
    fetch(`/api/v1/weather/satellite-scenes?${query}`, { signal: controller.signal })
      .then(async (response): Promise<Observations> => {
        if (!response.ok) throw new Error("Satellite catalogue unavailable");
        return response.json();
      })
      .then((observations) => {
        if (!controller.signal.aborted) setResult({ location, observations });
      })
      .catch(() => {
        if (!controller.signal.aborted) setResult({ location, observations: null });
      });
    return () => controller.abort();
  }, [location, retry]);

  if (!location) return null;
  const current = result?.location === location ? result : undefined;
  const observations = current?.observations;
  const latest = observations?.latest;
  const clearest = observations?.clearest;
  return <section className="sidebar-section" aria-labelledby="satellite-observations">
    <div className="section-title">
      <h2 id="satellite-observations">Satellite observations</h2><Satellite size={17} aria-hidden="true" />
    </div>
    <p className="imagery-source">Selected point {location.latitude.toFixed(4)}°, {location.longitude.toFixed(4)}°</p>
    {!current && <p className="empty" role="status">Finding recent Sentinel-2 scenes…</p>}
    {current && !observations && <p className="empty" role="status">
      Satellite catalogue unavailable.{" "}
      <button className="text-button" onClick={() => {
        setResult(undefined);
        setRetry(retry + 1);
      }}>Retry</button>
    </p>}
    {observations && !latest && <p className="empty">No Sentinel-2 scenes found in the past 30 days.</p>}
    {latest && <>
      <ScenePreview location={location} key={latest.id} title={clearest?.id === latest.id ? "Latest and clearest capture" : "Latest capture"} scene={latest} />
      {clearest && clearest.id !== latest.id
        && <ScenePreview location={location} key={clearest.id} title="Clearest recent capture" scene={clearest} />}
      <p className="imagery-source">Nearby points can share the same image. Cloud cover applies to the entire scene.</p>
      <p className="imagery-source">Contains Copernicus Sentinel data.{" "}
        <a href="https://browser.stac.dataspace.copernicus.eu/" target="_blank" rel="noreferrer">Copernicus Data Space Ecosystem</a>
      </p>
    </>}
  </section>;
}
