import { useEffect, useMemo, useState } from "react";
import { ChevronLeft, ChevronRight, Satellite } from "lucide-react";
import { getLayers } from "./data";
import {
  framesInOrder, frameTime, imageryLayers, rasterFrame,
  type LayerCatalog, type RasterOverlay,
} from "./imagery";
import type { Location } from "./weather";

type CatalogState =
  | { location: Location; catalog: LayerCatalog }
  | { location: Location; failed: true };

export function useImagery(location: Location | null) {
  const [state, setState] = useState<CatalogState>();
  const [layerId, setLayerId] = useState("");
  const [frameIndex, setFrameIndex] = useState<number>();
  const [retry, setRetry] = useState(0);
  const [, setExpiryTick] = useState(0);

  useEffect(() => {
    if (!location) return;
    const abort = new AbortController();
    getLayers(location, abort.signal).then(
      (catalog) => { if (!abort.signal.aborted) setState({ location, catalog }); },
      () => { if (!abort.signal.aborted) setState({ location, failed: true }); },
    );
    return () => abort.abort();
  }, [location, retry]);

  const current = state?.location === location ? state : undefined;
  const catalog = current && "catalog" in current ? current.catalog : undefined;
  const layers = catalog ? imageryLayers(catalog) : [];
  const layer = layers.find((item) => item.id === layerId);
  const frames = layer ? framesInOrder(layer) : [];
  const index = Math.min(frameIndex ?? frames.length - 1, frames.length - 1);
  const selected = frames[index];
  const attribution = selected?.frame.source.attribution || layer?.attribution || "";
  const now = Date.now();
  const raster = selected && location ? rasterFrame(selected.frame, location, now) : undefined;
  const rasterUrl = raster?.status === "ready" ? raster.url : undefined;
  const rasterBounds = raster?.status === "ready" ? raster.bounds : undefined;
  const isRainViewer = selected?.frame.source.provider === "RainViewer";
  const isGeoColour = selected?.frame.source.provider === "EUMETSAT";
  const overlay = useMemo<RasterOverlay | undefined>(
    () => rasterUrl && rasterBounds ? {
      url: rasterUrl, bounds: rasterBounds,
      attribution: isRainViewer ? "RainViewer" : attribution,
      maxZoom: isRainViewer ? 7 : isGeoColour ? 8 : undefined,
    } : undefined,
    [rasterUrl, rasterBounds, attribution, isRainViewer, isGeoColour],
  );

  const expiresAt = selected?.frame.expiresAt;
  useEffect(() => {
    if (!expiresAt) return;
    const delay = Date.parse(expiresAt) - now;
    if (!(delay > 0)) return;
    const timer = window.setTimeout(() => setExpiryTick((tick) => tick + 1), Math.min(delay, 2 ** 31 - 1));
    return () => window.clearTimeout(timer);
  }, [expiresAt, now]);

  return {
    overlay, selected, attribution, frames, index, layer, layers, raster, catalog,
    loading: location !== null && !current, failed: !!(current && "failed" in current),
    retry: () => { setState(undefined); setRetry((count) => count + 1); },
    selectLayer: (id: string) => { setLayerId(id); setFrameIndex(undefined); },
    selectFrame: setFrameIndex,
  };
}

const availability = {
  placeholder: "Sample frame only. Imagery is unavailable.",
  expired: "This imagery frame has expired.",
  unsupported: "This frame cannot be displayed as a raster tile layer.",
  uncovered: "This frame does not cover the selected location.",
};

export function ImageryControls({ imagery }: { imagery: ReturnType<typeof useImagery> }) {
  const { catalog, layer, layers, frames, index, selected, raster, attribution } = imagery;
  const [playing, setPlaying] = useState(false);
  const selectFrame = imagery.selectFrame;
  const canPlay = layer?.id === "meteosat-geocolour" && frames.length > 1;
  useEffect(() => {
    if (!playing || !canPlay) return;
    const timer = window.setInterval(() => {
      if (!document.hidden) selectFrame((previous) => ((previous ?? frames.length - 1) + 1) % frames.length);
    }, 2500);
    return () => window.clearInterval(timer);
  }, [playing, canPlay, selectFrame, frames.length]);

  const unavailable = raster && raster.status !== "ready";
  return <section className="sidebar-section imagery" aria-labelledby="imagery-heading">
    <div className="section-title"><h2 id="imagery-heading">Radar & satellite</h2><Satellite size={17} /></div>
    {imagery.loading && <p className="empty" role="status">Loading imagery catalog…</p>}
    {imagery.failed && <p className="empty" role="alert">Imagery catalog unavailable.{" "}
      <button className="text-button" onClick={imagery.retry}>Retry</button>
    </p>}
    {catalog && !layers.length && <p className="empty" role="status">
      {catalog.partial ? "Imagery sources are unavailable." : "No imagery layers for this location."}
    </p>}
    {!!layers.length && <>
      <label className="imagery-picker">Imagery layer
        <select value={layer?.id ?? ""} onChange={(event) => { setPlaying(false); imagery.selectLayer(event.target.value); }}>
          <option value="">Off</option>
          {layers.map((item) => <option key={item.id} value={item.id}>{item.title}</option>)}
        </select>
      </label>
      {catalog?.partial && <p className="empty" role="status">
        {catalog.unavailableSources?.includes("weather satellite")
          ? "Weather satellite tiles are unavailable for this map."
          : "Some imagery sources are unavailable."}
      </p>}
      {layer && !selected && <p className="empty">No dated frames are available for this layer.</p>}
      {selected && <>
        <div className="imagery-frame-meta">
          <time dateTime={new Date(selected.time).toISOString()}>{frameTime(selected.time)}</time>
          {(selected.frame.stale || catalog?.stale) && <span className="stale">Stale</span>}
        </div>
        {frames.length > 1 && <div className="imagery-timeline">
          <button type="button" aria-label="Previous frame" disabled={index < 1}
            onClick={() => imagery.selectFrame(index - 1)}><ChevronLeft size={17} /></button>
          <input type="range" aria-label="Imagery frame" aria-valuetext={frameTime(selected.time)}
            min={0} max={frames.length - 1} value={index}
            onChange={(event) => imagery.selectFrame(event.currentTarget.valueAsNumber)} />
          <button type="button" aria-label="Next frame" disabled={index >= frames.length - 1}
            onClick={() => imagery.selectFrame(index + 1)}><ChevronRight size={17} /></button>
        </div>}
        {canPlay && <button className="text-button" type="button" onClick={() => {
          if (!playing) selectFrame(0);
          setPlaying(!playing);
        }}>{playing ? "Pause cloud animation" : "Play cloud animation"}</button>}
        {selected.frame.source.provider === "EUMETSAT" &&
          <p className="imagery-source">Meteosat GeoColour imagery · EUMETSAT / NASA · <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noreferrer">CC BY 4.0</a></p>}
        {selected.frame.source.provider !== "RainViewer" && selected.frame.source.provider !== "EUMETSAT" &&
          <p className="imagery-source">{attribution}</p>}
        {unavailable && <p className="empty" role="status">{availability[raster.status]}</p>}
      </>}
    </>}
  </section>;
}
