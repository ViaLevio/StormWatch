# RainViewer radar feasibility

The public Weather Maps catalog returned 13 historical frames and zero nowcast
frames. The latest frame was timestamped 08:50 UTC on 28 November 2026. A
zoom-7 PNG tile covering the Sofia test point returned 9,348 bytes. A successful
tile response does not establish radar station coverage or precipitation detection.

RainViewer documents historical frames at ten-minute intervals, zoom capped at
7, and 100 requests per IP per minute. The free service is intended for personal
and educational use, with source credit requested. Confirm the intended
deployment terms and consider other radar feeds if required. Handle missing
frames, tiles and throttling without implying that precipitation is absent.
[API documentation](https://www.rainviewer.com/api.html) ·
[API transition](https://www.rainviewer.com/api/transition-faq.html)
