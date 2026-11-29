const sourceUrl = "https://extwiki.eodc.eu/GFM/PUM/Products/S-1-Observed-Flood-Extent";

export type FloodView = "extent" | "footprint" | "off";

export function FloodObservations({ day, today, onDay, view, onView, hasLocation }: {
  day: string;
  today: string;
  onDay: (day: string) => void;
  view: FloodView;
  onView: (view: FloodView) => void;
  hasLocation: boolean;
}) {
  return <section className="sidebar-section" aria-labelledby="flood-observations-heading">
    <div className="section-title"><h2 id="flood-observations-heading">Flood observations</h2></div>
    {!hasLocation && <p className="empty">Select a map location to see the layer.</p>}
    <label className="imagery-picker">Observation date (UTC)
      <input type="date" min="2021-11-07" max={today} value={day}
        onChange={(event) => onDay(event.currentTarget.value)} />
    </label>
    <label className="imagery-picker">Flood layer
      <select value={view} onChange={(event) => onView(event.currentTarget.value as FloodView)}>
        <option value="extent">Observed flood extent</option>
        <option value="footprint">Satellite observation footprint</option>
        <option value="off">Off</option>
      </select>
    </label>
    <p className="empty">These are dated satellite observations. A blank flood layer can mean no detection or no observation. Use the footprint layer to check where the satellite collected data that day.</p>
    <p className="imagery-source"><a href={sourceUrl} target="_blank" rel="noreferrer">Copernicus EMS Global Flood Monitoring</a></p>
  </section>;
}
