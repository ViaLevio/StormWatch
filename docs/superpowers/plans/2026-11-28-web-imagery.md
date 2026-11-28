# Web radar and satellite controls

Use the existing v1 layer catalog in the browser and keep fixture URLs as
metadata-only examples. Radar and satellite are selectable, with one frame
shown at a time. Keep the controls and source information usable when a
frame cannot be rendered.

1. Test catalog requests, frame ordering, geographic coverage, and template
   exclusion before implementing the data helpers.
2. Add the imagery panel, timeline, UTC time and attribution. Integrate
   supported raster frames into the existing map below the hazard overlays.
3. Verify the production build, test suite, and browser behavior using the
   current fixture catalog and a synthetic, renderable tile.
