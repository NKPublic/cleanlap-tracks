# CleanLap Tracks Catalog

Static, offline-ready track catalog for **CleanLap**, covering **86 US road-course & club-track (HPDE) venues** (**130 layouts** total).

- `index.json`: **~68 KB** — catalog listing (names, venues, cities/states, directions, lengths, map centers, versions, and verification status).
- `tracks/*.json`: **~1.2 MB total** (~9.7 KB average per layout) — individual files matching CleanLap's `Track` JSON schema.

## Hosting on GitHub Pages (Free, No App Source Needed)

1. Create a **public** GitHub repository (e.g. `cleanlap-tracks`). Keep CleanLap's Xcode source code separate/private.
2. Push the contents of this folder to the `main` branch.
3. In GitHub: **Settings → Pages → Build and deployment → Source: Deploy from a branch (`main` / `/ (root)`)**.
4. Your catalog is served over HTTPS at:
   - `https://<your-username>.github.io/cleanlap-tracks/index.json`
   - `https://<your-username>.github.io/cleanlap-tracks/tracks/<track-id>.json`

To add a track or fix a Start/Finish gate later, update the JSON file, bump `version` for that track (and `catalogVersion`) in `index.json`, and push—no App Store update required.

## Verification Status Legend

Every entry in `index.json` includes an honest `verificationStatus`:

| Status | Meaning |
| :--- | :--- |
| `verified` | Exact Start/Finish coordinates, direction, and sectors cross-checked against survey/reference data (currently the 6 Texas starter layouts: COTA, MSR Houston, Eagles Canyon Raceway, Harris Hill Raceway). |
| `osm_named_sf_straight` | Start/Finish placed on an OpenStreetMap way explicitly named Start/Finish or Front/Main Straight. |
| `pit_straight_inferred` | Start/Finish placed at the midpoint of the straight segment running parallel to the track's OSM pit lane. |
| `estimated_straight` | Start/Finish placed at the midpoint of the track's longest straightaway (no pit lane mapped in OSM). |

Users can adjust or duplicate any Start/Finish or sector gate inside CleanLap's satellite track editor.

## Not Yet Included (Missing/Incomplete in OpenStreetMap)

These 5 active US facilities currently lack a complete paved `highway=raceway` centerline loop in OpenStreetMap and should be added manually or mapped in OSM:

- **The FIRM** (Starke, FL) — only a 211 m stub in OSM
- **Circuit Grand Bayou** (Belle Rose, LA) — only a `leisure=stadium` boundary polygon in OSM
- **Hedge Hollow Raceway** (Adrian, MO) — only a 351 m stub in OSM
- **New York Safety Track** (Davenport, NY) — not mapped as `highway=raceway` in OSM
- **BMW Performance Center East** (Greer, SC) — open non-loop handling segments in OSM

## Attribution & License

Track centerlines are derived from **OpenStreetMap** data (**© OpenStreetMap contributors**), available under the **Open Database License (ODbL)**. See [LICENSE.md](LICENSE.md) for details.
