import { useEffect, useRef, useState, type FormEvent } from "react";
import { parseCoordinates, searchPlaces } from "./placeSearch";
import type { Location } from "./weather";

export function LocationEditor({ location, onChoose, onClose }: {
  location: Location | null;
  onChoose: (location: Location) => void;
  onClose: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const pending = useRef<AbortController | null>(null);
  const [query, setQuery] = useState("");
  const [places, setPlaces] = useState<Location[]>([]);
  const [status, setStatus] = useState("");

  useEffect(() => {
    dialog.current?.showModal();
    return () => pending.current?.abort();
  }, []);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const input = query.trim();
    const point = parseCoordinates(input);
    if (point) {
      onChoose(point);
      return;
    }
    if (!input || input.length < 2) {
      setStatus("Enter a place name or coordinates.");
      return;
    }
    if (/^[+-]?[\d.][\d.,+\-\s°NSEW]+$/i.test(input) && input.includes(",")) {
      setStatus("Enter a valid latitude and longitude, such as 25.9° N, 65.0° E.");
      return;
    }
    pending.current?.abort();
    const controller = new AbortController();
    pending.current = controller;
    setPlaces([]);
    setStatus("Searching…");
    try {
      const matches = await searchPlaces(input, AbortSignal.any([controller.signal, AbortSignal.timeout(8000)]));
      if (!controller.signal.aborted) {
        setPlaces(matches);
        setStatus(matches.length ? "" : "No places found. Try adding a country or enter coordinates.");
      }
    } catch {
      if (!controller.signal.aborted) setStatus("Place search is unavailable. You can still enter coordinates.");
    }
  }

  return <dialog ref={dialog} className="location-editor" aria-labelledby="location-editor-heading" onClose={onClose}>
    <h2 id="location-editor-heading">Edit location</h2>
    <form onSubmit={submit}>
      <label htmlFor="location-query">Place name or latitude, longitude</label>
      <div className="location-editor-input">
        <input id="location-query" value={query} maxLength={120}
          placeholder={location ? `${location.latitude.toFixed(4)}, ${location.longitude.toFixed(4)}` : "e.g. Plovdiv, Bulgaria"}
          onChange={(event) => {
            pending.current?.abort();
            setQuery(event.target.value);
            setStatus("");
            setPlaces([]);
          }} autoFocus />
        <button type="submit">{parseCoordinates(query) ? "Use location" : "Search"}</button>
      </div>
    </form>
    {status && <p className="empty" role="status">{status}</p>}
    {places.length > 0 && <>
      <ul className="location-results">
        {places.map((place) => <li key={`${place.name}:${place.latitude}:${place.longitude}`}>
          <button type="button" onClick={() => onChoose(place)}>
            {place.name}<small>{place.latitude.toFixed(4)}°, {place.longitude.toFixed(4)}°</small>
          </button>
        </li>)}
      </ul>
      <p className="empty">Place data by <a href="https://www.geonames.org/" target="_blank" rel="noreferrer">GeoNames</a></p>
    </>}
    <button type="button" onClick={() => dialog.current?.close()}>Cancel</button>
  </dialog>;
}
