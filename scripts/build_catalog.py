import datetime
import json
import math
import os
import re
from collections import defaultdict

BASE_DIR = "/Users/nate/cleanlap-tracks"
SCRIPTS_DIR = os.path.join(BASE_DIR, "scripts")
TRACKS_DIR = os.path.join(BASE_DIR, "tracks")
OSM_PATH = os.path.join(SCRIPTS_DIR, "osm_us_ways.json")
FACILITIES_PATH = os.path.join(SCRIPTS_DIR, "us_facilities.json")
TEXAS_SEED_PATH = "/Users/nate/CleanLap/Packages/CleanLapCore/Sources/CleanLapCore/Resources/texas_tracks.json"

R_EARTH = 6371000.0

# Known official driving directions for major US road courses & club tracks.
# Multi-direction tracks list both, e.g. ["CCW", "CW"].
KNOWN_DIRECTIONS = {
    "barber": ["CW"],
    "talladega-gp": ["CCW", "CW"],
    "amp-az": ["CW"],
    "firebird-az": ["CW", "CCW"],
    "buttonwillow": ["CW", "CCW"],
    "chuckwalla": ["CCW", "CW"],
    "laguna-seca": ["CCW"],
    "sonoma": ["CW"],
    "thunderhill": ["CCW"],
    "willow-springs": ["CW"],
    "high-plains": ["CW", "CCW"],
    "pueblo-co": ["CCW"],
    "lime-rock": ["CW"],
    "thompson": ["CW"],
    "daytona": ["CCW"],
    "homestead": ["CCW"],
    "jenningsgp": ["CCW"],
    "sebring": ["CW"],
    "amp-ga": ["CCW"],
    "road-atlanta": ["CW"],
    "roebling-road": ["CW"],
    "autobahn": ["CCW", "CW"],
    "blackhawk-farms": ["CW"],
    "ims": ["CW"],
    "putnam-park": ["CW"],
    "ncm": ["CW"],
    "nola": ["CW"],
    "palmer": ["CCW", "CW"],
    "gingerman": ["CW"],
    "grattan": ["CW", "CCW"],
    "waterford-hills": ["CW"],
    "brainerd": ["CW"],
    "ozarks": ["CW"],
    "hastings": ["CW"],
    "lvms": ["CCW", "CW"],
    "spring-mountain": ["CW", "CCW"],
    "club-motorsports": ["CW"],
    "nhms": ["CCW"],
    "njmp": ["CW"],
    "watkins-glen": ["CW"],
    "charlotte": ["CCW"],
    "nccar": ["CW", "CCW"],
    "mid-ohio": ["CW"],
    "nelson-ledges": ["CW"],
    "hallett": ["CCW", "CW"],
    "orp": ["CW", "CCW"],
    "pir": ["CW"],
    "pittrace": ["CW"],
    "pocono": ["CCW"],
    "cmp": ["CW"],
    "msr-cresson": ["CCW", "CW"],
    "tms": ["CCW"],
    "umc": ["CCW"],
    "dominion": ["CW"],
    "vir": ["CW"],
    "pacific-raceways": ["CCW"],
    "ridge": ["CCW"],
    "summit-point": ["CW"],
    "road-america": ["CW"],
}

# Venues that genuinely operate multiple physically distinct road-course circuits.
# Single-circuit venues emit only their primary full course (plus CW/CCW if bidirectional).
MULTI_LAYOUT_VENUES = {
    "thunderhill": ["5-Mile", "East", "West"],
    "willow-springs": ["Big Willow", "Streets of Willow", "Horse Thief Mile"],
    "thermal-club": ["Twin Palms", "South Palm", "Desert"],
    "autobahn": ["Full", "South", "North"],
    "ncm": ["Grand Full", "West", "East"],
    "spring-mountain": ["Charleston Peak Full", "West", "East"],
    "ozarks": ["Full", "Shorter"],
    "njmp": ["Thunderbolt", "Lightning"],
    "pittrace": ["Full", "North"],
    "msr-cresson": ["3.1", "1.7", "1.3"],
    "umc": ["Full", "Outer", "East"],
    "vir": ["Grand", "Full", "North"],
    "summit-point": ["Shenandoah", "Main", "Jefferson"],
    "firebird-az": ["Main", "East", "West"],
    "brainerd": ["Donnybrooke", "Competition"],
    "pocono": ["Full", "North"],
    "ridge": ["Full", "Course 2"],
}

SF_STRAIGHT_NAME_RE = re.compile(
    r"\b(start\s*/?\s*finish|s/f|front\s*straight|main\s*straight|pit\s*straight|start\s*straight)\b",
    re.IGNORECASE,
)

EXCLUDE_NAME_RE = re.compile(
    r"\b(kart|karting|go[- ]?kart|midget|pit\s*lane|pitlane|pit\s*road|pit\s*exit|pit\s*entry|"
    r"paddock|drag|dragstrip|dragway|strip|return\s*road|skid|autocross|drift|motocross|"
    r"bmx|dirt|mud|oval\s*only|long\s*lap|rally|escape|runoff|service|garage|warm[- ]?up)\b",
    re.IGNORECASE,
)

PIT_NAME_RE = re.compile(r"\b(pit\s*lane|pitlane|pit\s*road|pit)\b", re.IGNORECASE)
EXCLUDE_SURFACES = {"dirt", "gravel", "unpaved", "sand", "clay", "grass", "mud", "ground"}


def haversine(a, b):
    p1, p2 = math.radians(a["lat"]), math.radians(b["lat"])
    dp = math.radians(b["lat"] - a["lat"])
    dl = math.radians(b["lon"] - a["lon"])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * R_EARTH * math.asin(min(1.0, math.sqrt(h)))


def bearing_deg(a, b):
    p1, p2 = math.radians(a["lat"]), math.radians(b["lat"])
    dl = math.radians(b["lon"] - a["lon"])
    y = math.sin(dl) * math.cos(p2)
    x = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(y, x)) + 360.0) % 360.0


def ang_diff(a, b):
    d = abs((a % 360.0) - (b % 360.0))
    return min(d, 360.0 - d)


def offset_point(lat, lon, brg_deg, dist_m):
    rad = math.radians(brg_deg)
    dlat = (dist_m * math.cos(rad)) / 111320.0
    dlon = (dist_m * math.sin(rad)) / (111320.0 * max(1e-6, math.cos(math.radians(lat))))
    return {"latitude": round(lat + dlat, 7), "longitude": round(lon + dlon, 7)}


def to_enu(pt, lat0, lon0):
    x = (pt["lon"] - lon0) * 111320.0 * math.cos(math.radians(lat0))
    y = (pt["lat"] - lat0) * 111320.0
    return (x, y)


def signed_area(geom):
    lat0 = sum(g["lat"] for g in geom) / len(geom)
    lon0 = sum(g["lon"] for g in geom) / len(geom)
    pts = [to_enu(g, lat0, lon0) for g in geom]
    area = 0.0
    for i in range(len(pts) - 1):
        area += pts[i][0] * pts[i + 1][1] - pts[i + 1][0] * pts[i][1]
    return area / 2.0


def geom_length(geom):
    return sum(haversine(geom[i], geom[i + 1]) for i in range(len(geom) - 1))


def geom_center(geom):
    return {
        "lat": sum(p["lat"] for p in geom) / len(geom),
        "lon": sum(p["lon"] for p in geom) / len(geom),
    }


def is_pit_way(w):
    tags = w.get("tags", {})
    txt = f"{tags.get('name', '')} {tags.get('raceway', '')} {tags.get('service', '')}"
    return bool(PIT_NAME_RE.search(txt)) or tags.get("raceway") == "pit_lane"


def is_excluded_way(w):
    tags = w.get("tags", {})
    surf = tags.get("surface", "").lower()
    if surf in EXCLUDE_SURFACES:
        return True
    if tags.get("raceway") in {"pit_lane", "karting", "drag"}:
        return True
    name = tags.get("name", "")
    if name and EXCLUDE_NAME_RE.search(name):
        return True
    if tags.get("sport") in {"karting", "motocross", "bmx", "horse_racing", "cycling", "running"}:
        return True
    return False


def way_center_dist(w, lat, lon):
    g = w.get("geometry", [])
    if not g:
        return 1e9
    return min(haversine({"lat": lat, "lon": lon}, g[0]), haversine({"lat": lat, "lon": lon}, g[len(g) // 2]))


def cumulative_distances(geom):
    dists = [0.0]
    for i in range(len(geom) - 1):
        dists.append(dists[-1] + haversine(geom[i], geom[i + 1]))
    return dists


def point_and_bearing_at(geom, cum, target_dist):
    total = cum[-1]
    d = max(0.0, min(total, target_dist))
    for i in range(len(cum) - 1):
        if cum[i] <= d <= cum[i + 1]:
            span = cum[i + 1] - cum[i]
            t = 0.0 if span < 1e-9 else (d - cum[i]) / span
            a, b = geom[i], geom[i + 1]
            pt = {
                "lat": a["lat"] + t * (b["lat"] - a["lat"]),
                "lon": a["lon"] + t * (b["lon"] - a["lon"]),
            }
            return pt, bearing_deg(a, b)
    return geom[0], bearing_deg(geom[0], geom[1])


def split_ways_at_shared_nodes(ways):
    """Splits OSM ways wherever they intersect another way at an interior node so junctions become graph vertices."""
    node_counts = defaultdict(int)
    for w in ways:
        for nid in set(w["nodes"]):
            node_counts[nid] += 1

    split_segments = []
    for w in ways:
        nodes = w["nodes"]
        geom = w["geometry"]
        if len(nodes) != len(geom) or len(nodes) < 2:
            continue
        tags = w.get("tags", {})
        oneway = tags.get("oneway") == "yes"
        start_i = 0
        for i in range(1, len(nodes) - 1):
            if node_counts[nodes[i]] > 1:
                split_segments.append({
                    "id": f"{w['id']}:{start_i}",
                    "orig_id": w["id"],
                    "nodes": nodes[start_i:i + 1],
                    "geometry": geom[start_i:i + 1],
                    "oneway": oneway,
                    "name": tags.get("name", ""),
                })
                start_i = i
        split_segments.append({
            "id": f"{w['id']}:{start_i}",
            "orig_id": w["id"],
            "nodes": nodes[start_i:],
            "geometry": geom[start_i:],
            "oneway": oneway,
            "name": tags.get("name", ""),
        })
    return split_segments


def loop_turn_total_deg(geom):
    """Sum of absolute heading changes around a loop (ovals ~360°, road courses >> 600°)."""
    total = 0.0
    n = len(geom) - 1
    if n < 3:
        return 0.0
    prev_b = None
    for i in range(n):
        if haversine(geom[i], geom[i + 1]) < 1.5:
            continue
        b = bearing_deg(geom[i], geom[i + 1])
        if prev_b is not None:
            total += ang_diff(prev_b, b)
        prev_b = b
    return total


def extract_candidate_loops(ways, fac_name):
    """Extracts clean closed loops (1,100m - 8,500m) from closed ways and junction-split way graphs."""
    candidates = []

    # 1. Directly closed single ways (before splitting, preserving clean unsplit loops)
    for w in ways:
        g = w.get("geometry", [])
        if len(g) < 4:
            continue
        if w["nodes"][0] == w["nodes"][-1] or haversine(g[0], g[-1]) < 4.0:
            if g[0] != g[-1]:
                g = list(g) + [dict(g[0])]
            length = geom_length(g)
            area = abs(signed_area(g))
            compactness = area / max(1.0, length * length)
            if 1100.0 <= length <= 8500.0 and compactness >= 0.002:
                tags = w.get("tags", {})
                oneway_dir = ("CCW" if signed_area(g) > 0 else "CW") if tags.get("oneway") == "yes" else None
                candidates.append({
                    "geom": g,
                    "length": length,
                    "area": area,
                    "turn_deg": loop_turn_total_deg(g),
                    "name": tags.get("name", ""),
                    "oneway_dir": oneway_dir,
                    "source": "closed_way",
                })

    # 2. Split all ways at shared interior nodes and stitch directed + undirected cycles.
    segments = split_ways_at_shared_nodes(ways)
    if segments:
        # Collapse geometric gaps <= 3.5m using a simple union-find on node coords
        node_coord = {}
        for seg in segments:
            node_coord[seg["nodes"][0]] = seg["geometry"][0]
            node_coord[seg["nodes"][-1]] = seg["geometry"][-1]

        dir_adj = defaultdict(list)
        undir_adj = defaultdict(list)
        seg_by_id = {}
        for seg in segments:
            sid = seg["id"]
            seg_by_id[sid] = seg
            n0, n1 = seg["nodes"][0], seg["nodes"][-1]
            g = seg["geometry"]
            wl = geom_length(g)
            if wl < 1.0 or n0 == n1:
                continue
            dir_adj[n0].append((sid, n1, g, wl))
            undir_adj[n0].append((sid, n1, g, wl))
            if not seg["oneway"]:
                dir_adj[n1].append((sid, n0, list(reversed(g)), wl))
            undir_adj[n1].append((sid, n0, list(reversed(g)), wl))

        # Rank seed nodes by longest outgoing segment so we start on the main straightaway
        def find_cycles(adj, max_depth=64, max_cycles=30, max_iters_per_seed=8000):
            found = []
            seen_sets = set()
            seed_edges = []
            for u, elist in adj.items():
                for edge in elist:
                    seed_edges.append((edge[3], u, edge))
            seed_edges.sort(key=lambda x: x[0], reverse=True)

            tried_starts = set()
            for _, start, first_edge in seed_edges[:18]:
                if len(found) >= max_cycles:
                    break
                if (start, first_edge[0]) in tried_starts:
                    continue
                tried_starts.add((start, first_edge[0]))
                wid0, nxt0, g0, wl0 = first_edge
                end_hdg0 = bearing_deg(g0[max(0, len(g0) - 3)], g0[-1])
                stack = [(nxt0, [wid0], {start, nxt0}, [g0], wl0, end_hdg0)]
                iters = 0
                while stack and iters < max_iters_per_seed:
                    iters += 1
                    cur, used, visited_nodes, segs, dist, last_hdg = stack.pop()
                    if len(used) >= max_depth or dist > 8600.0:
                        continue
                    edges = adj.get(cur, [])
                    scored = []
                    for wid, nxt, g, wl in edges:
                        if wid in used:
                            continue
                        start_hdg = bearing_deg(g[0], g[min(2, len(g) - 1)])
                        turn = ang_diff(last_hdg, start_hdg)
                        if turn > 155.0:
                            continue
                        # Prefer smoother continuations and returning to start once > 1.3km
                        close_bonus = 60.0 if (nxt == start and dist + wl >= 1300.0) else 0.0
                        score = (180.0 - turn) + close_bonus + min(30.0, wl / 80.0)
                        scored.append((score, wid, nxt, g, wl))
                    scored.sort(key=lambda x: x[0])
                    for _, wid, nxt, g, wl in scored:
                        nd = dist + wl
                        if nxt == start and 1100.0 <= nd <= 8500.0:
                            sig = frozenset(used + [wid])
                            if sig not in seen_sets:
                                seen_sets.add(sig)
                                full_g = []
                                for seg_g in segs + [g]:
                                    full_g.extend(seg_g[1:] if full_g else seg_g)
                                if haversine(full_g[0], full_g[-1]) < 8.0:
                                    full_g[-1] = dict(full_g[0])
                                    area = abs(signed_area(full_g))
                                    comp = area / max(1.0, nd * nd)
                                    if comp >= 0.002:
                                        ow_cnt = sum(1 for k in (used + [wid]) if seg_by_id[k]["oneway"])
                                        found.append({
                                            "geom": full_g,
                                            "length": geom_length(full_g),
                                            "area": area,
                                            "turn_deg": loop_turn_total_deg(full_g),
                                            "name": "",
                                            "oneway_dir": ("CCW" if signed_area(full_g) > 0 else "CW") if ow_cnt >= max(1, (len(used) + 1) // 2) else None,
                                            "source": "stitched_graph",
                                        })
                                        if len(found) >= max_cycles:
                                            break
                        elif nxt not in visited_nodes and nd < 8500.0:
                            end_hdg = bearing_deg(g[max(0, len(g) - 3)], g[-1])
                            stack.append((nxt, used + [wid], visited_nodes | {nxt}, segs + [g], nd, end_hdg))
                    if len(found) >= max_cycles:
                        break
            return found

        dir_cycles = find_cycles(dir_adj)
        candidates.extend(dir_cycles)
        undir_cycles = find_cycles(undir_adj, max_cycles=14)
        candidates.extend(undir_cycles)

    if not candidates:
        return []

    # Score loops to strongly prefer real road courses over simple ovals & tiny kart tracks:
    # - Road courses have length >= 1,600m and total turn angle >> 500° (ovals are ~360°).
    def loop_score(c):
        is_road = 1 if c["turn_deg"] >= 500.0 else 0
        len_score = min(c["length"], 6500.0) / 1000.0
        if c["length"] < 1500.0:
            len_score -= 1.5
        return (is_road, len_score, 1 if c["oneway_dir"] else 0, c["turn_deg"])

    candidates.sort(key=loop_score, reverse=True)

    # Deduplicate near-identical loops (same center within 60m and length within 8%).
    deduped = []
    for c in candidates:
        cc = geom_center(c["geom"])
        if any(
            haversine(cc, geom_center(d["geom"])) < 60.0 and abs(c["length"] - d["length"]) / max(1.0, d["length"]) < 0.08
            for d in deduped
        ):
            continue
        deduped.append(c)

    # Keep up to 3 layouts ONLY for genuinely multi-circuit venues; single-course venues keep their best full loop.
    max_layouts = len(MULTI_LAYOUT_VENUES.get(fac_name, [])) if isinstance(fac_name, str) and fac_name in MULTI_LAYOUT_VENUES else 1
    kept = [deduped[0]]
    for c in deduped[1:]:
        if len(kept) >= max_layouts:
            break
        if c["length"] < 1500.0 or c["turn_deg"] < 480.0:
            continue
        cc = geom_center(c["geom"])
        if any(
            haversine(cc, geom_center(k["geom"])) < 140.0 and abs(c["length"] - k["length"]) / max(1.0, k["length"]) < 0.16
            for k in kept
        ):
            continue
        kept.append(c)
    return kept


def find_sf_index_and_source(geom, pit_ways, named_sf_ways):
    """Finds the best Start/Finish index: OSM named S/F straight, pit-lane straight, or longest straight."""
    n = len(geom) - 1
    if n < 4:
        return 0, "estimated_straight"

    cum = cumulative_distances(geom)
    total = cum[-1]

    # 1. Check explicitly named Start/Finish or Front/Main Straight OSM ways.
    if named_sf_ways:
        sf_pts = []
        for nw in named_sf_ways:
            ng = nw.get("geometry", [])
            if ng:
                sf_pts.append(ng[len(ng) // 2])
        if sf_pts:
            best_i = min(range(n), key=lambda i: min(haversine(geom[i], sp) for sp in sf_pts))
            best_d = min(haversine(geom[best_i], sp) for sp in sf_pts)
            if best_d <= 35.0:
                return best_i, "osm_named_sf_straight"

    # Collect pit-lane sample points
    pit_pts = []
    for pw in pit_ways:
        pg = pw.get("geometry", [])
        step = max(1, len(pg) // 12)
        for i in range(0, len(pg), step):
            pit_pts.append(pg[i])

    # Score every point along the loop for straightness over ±35m window
    straight_scores = []
    for i in range(n):
        d = cum[i]
        p_back, _ = point_and_bearing_at(geom, cum, (d - 35.0) % total)
        p_mid = geom[i]
        p_fwd, _ = point_and_bearing_at(geom, cum, (d + 35.0) % total)
        b1 = bearing_deg(p_back, p_mid)
        b2 = bearing_deg(p_mid, p_fwd)
        turn = ang_diff(b1, b2)
        if turn > 12.0:
            straight_scores.append((0.0, 1e9))
            continue
        min_pit = 1e9
        if pit_pts:
            for pp in pit_pts:
                dist = haversine(p_mid, pp)
                if dist < min_pit:
                    min_pit = dist
        straight_scores.append((max(0.0, 12.0 - turn), min_pit))

    # 2. Prefer straight segments parallel/adjacent to pit lane (6m .. 75m away).
    if pit_pts:
        pit_candidates = [
            (i, score[1]) for i, score in enumerate(straight_scores)
            if score[0] >= 5.0 and 6.0 <= score[1] <= 75.0
        ]
        if pit_candidates:
            pit_candidates.sort(key=lambda x: x[0])
            best_run = []
            cur_run = [pit_candidates[0]]
            for item in pit_candidates[1:]:
                if item[0] - cur_run[-1][0] <= 5:
                    cur_run.append(item)
                else:
                    if len(cur_run) > len(best_run):
                        best_run = cur_run
                    cur_run = [item]
            if len(cur_run) > len(best_run):
                best_run = cur_run
            if best_run:
                mid_idx = best_run[len(best_run) // 2][0]
                return mid_idx, "pit_straight_inferred"

    # 3. Fallback: midpoint of the longest straightaway run.
    best_run_len = -1.0
    best_mid_dist = 0.0
    run_start_dist = None
    for i in range(n):
        if straight_scores[i][0] >= 4.0:
            if run_start_dist is None:
                run_start_dist = cum[i]
        else:
            if run_start_dist is not None:
                rlen = cum[i] - run_start_dist
                if rlen > best_run_len:
                    best_run_len = rlen
                    best_mid_dist = run_start_dist + rlen * 0.5
                run_start_dist = None
    if run_start_dist is not None:
        rlen = total - run_start_dist
        if rlen > best_run_len:
            best_run_len = rlen
            best_mid_dist = run_start_dist + rlen * 0.5

    best_i = min(range(n), key=lambda i: abs(cum[i] - best_mid_dist))
    return best_i, "estimated_straight"


def rotate_loop(geom, start_idx):
    ring = geom[:-1]
    rot = ring[start_idx:] + ring[:start_idx]
    rot.append(dict(rot[0]))
    return rot


def make_gate(gate_id, name, kind, center_pt, heading, half_width_m, dist_from_start_m):
    left_brg = (heading - 90.0) % 360.0
    right_brg = (heading + 90.0) % 360.0
    return {
        "id": gate_id,
        "name": name,
        "kind": kind,
        "pointA": offset_point(center_pt["lat"], center_pt["lon"], left_brg, half_width_m),
        "pointB": offset_point(center_pt["lat"], center_pt["lon"], right_brg, half_width_m),
        "center": {
            "latitude": round(center_pt["lat"], 7),
            "longitude": round(center_pt["lon"], 7),
        },
        "expectedHeadingDegrees": round(heading, 2),
        "headingToleranceDegrees": 75.0,
        "halfWidthMeters": half_width_m,
        "distanceFromStartMeters": round(dist_from_start_m, 1),
    }


def make_track_json(track_id, name, short_name, venue, city_state, direction, loop, sf_half_width=14.0):
    area = signed_area(loop)
    native = "CCW" if area > 0 else "CW"
    if native != direction:
        loop = list(reversed(loop))
    cum = cumulative_distances(loop)
    total_len = cum[-1]

    pt_ahead, _ = point_and_bearing_at(loop, cum, min(18.0, total_len * 0.01))
    sf_hdg = bearing_deg(loop[0], pt_ahead) if haversine(loop[0], pt_ahead) > 3.0 else bearing_deg(loop[0], loop[1])

    sf_gate = make_gate(f"{track_id}-sf", "Start / Finish", "startFinish", loop[0], sf_hdg, sf_half_width, 0.0)

    sector_gates = []
    for s_idx, sd in enumerate([total_len / 3.0, 2.0 * total_len / 3.0]):
        spt, _ = point_and_bearing_at(loop, cum, sd)
        pb, _ = point_and_bearing_at(loop, cum, max(0.0, sd - 6.0))
        pf, _ = point_and_bearing_at(loop, cum, min(total_len, sd + 6.0))
        sbrg = bearing_deg(pb, pf) if haversine(pb, pf) > 2.0 else bearing_deg(loop[0], loop[1])
        sector_gates.append(make_gate(f"{track_id}-s{s_idx + 1}", f"Sector {s_idx + 1}", "sector", spt, sbrg, 15.0, sd))

    centerline = [{"latitude": round(p["lat"], 7), "longitude": round(p["lon"], 7)} for p in loop]
    return {
        "id": track_id,
        "name": name,
        "shortName": short_name,
        "venue": venue,
        "cityState": city_state,
        "country": "USA",
        "direction": direction,
        "lengthMeters": round(total_len, 1),
        "isCustom": False,
        "attribution": "Track geometry © OpenStreetMap contributors (ODbL)",
        "startFinishGate": sf_gate,
        "sectorGates": sector_gates,
        "centerline": centerline,
    }


def main():
    os.makedirs(TRACKS_DIR, exist_ok=True)
    osm_data = json.load(open(OSM_PATH))["elements"]
    facs = json.load(open(FACILITIES_PATH))
    texas_tracks = json.load(open(TEXAS_SEED_PATH))

    all_tracks = []
    index_entries = []
    today = datetime.date.today().isoformat()

    # 1. Seed the 6 already-verified Texas layouts.
    for t in texas_tracks:
        tid = t["id"]
        rel_file = f"tracks/{tid}.json"
        with open(os.path.join(TRACKS_DIR, f"{tid}.json"), "w") as out:
            json.dump(t, out, separators=(",", ":"))
        all_tracks.append(t)
        cl = t["centerline"]
        center = {
            "latitude": round(sum(p["latitude"] for p in cl) / len(cl), 6),
            "longitude": round(sum(p["longitude"] for p in cl) / len(cl), 6),
        }
        index_entries.append({
            "id": tid,
            "name": t["name"],
            "shortName": t["shortName"],
            "venue": t["venue"],
            "cityState": t["cityState"],
            "state": "TX",
            "country": "USA",
            "direction": t["direction"],
            "lengthMeters": t["lengthMeters"],
            "sectorCount": len(t["sectorGates"]) + 1,
            "center": center,
            "version": 1,
            "file": rel_file,
            "verificationStatus": "verified",
        })

    # 2. Extract remaining US facilities.
    missing = []
    built_facs = 0
    for f in facs:
        slug = f["slug"]
        nearby = [w for w in osm_data if way_center_dist(w, f["lat"], f["lon"]) <= f["radius"] + 500]
        pit_ways = [w for w in nearby if is_pit_way(w)]
        course_ways = [w for w in nearby if not is_excluded_way(w) and not is_pit_way(w)]
        named_sf_ways = [w for w in course_ways if SF_STRAIGHT_NAME_RE.search(w.get("tags", {}).get("name", ""))]

        loops = extract_candidate_loops(course_ways, slug)
        if not loops:
            missing.append(slug)
            print(f"[MISS] {slug:18s} ({f['cityState']}) nearby={len(nearby)} course={len(course_ways)} pits={len(pit_ways)}")
            continue

        built_facs += 1
        dirs_pref = KNOWN_DIRECTIONS.get(slug)
        friendly_labels = MULTI_LAYOUT_VENUES.get(slug, [])

        for li, cand in enumerate(loops):
            raw_label = cand["name"].strip()
            if len(loops) == 1:
                layout_suffix = ""
                layout_slug = slug
                short_base = f["short"]
            elif li < len(friendly_labels):
                lbl = friendly_labels[li]
                lbl_slug = re.sub(r"[^a-z0-9]+", "-", lbl.lower()).strip("-")
                layout_suffix = f" - {lbl}"
                layout_slug = f"{slug}-{lbl_slug}"
                short_base = f"{f['short']} {lbl[:10]}"
            else:
                if raw_label and raw_label.lower() != f["venue"].lower() and len(raw_label) <= 26:
                    clean_lbl = re.sub(r"\s*\(.*?\)\s*", "", raw_label).strip()
                    clean_lbl_slug = re.sub(r"[^a-z0-9]+", "-", clean_lbl.lower()).strip("-")
                    layout_suffix = f" - {clean_lbl}"
                    layout_slug = f"{slug}-{clean_lbl_slug[:18]}"
                    short_base = f"{f['short']} {clean_lbl[:10]}"
                else:
                    layout_suffix = f" - Layout {li + 1}"
                    layout_slug = f"{slug}-l{li + 1}"
                    short_base = f"{f['short']} L{li + 1}"

            if dirs_pref and li == 0:
                directions = dirs_pref
            elif cand["oneway_dir"]:
                directions = [cand["oneway_dir"]]
            elif dirs_pref:
                directions = [dirs_pref[0]]
            else:
                directions = ["CW"]

            sf_idx, sf_source = find_sf_index_and_source(cand["geom"], pit_ways, named_sf_ways)
            rotated = rotate_loop(cand["geom"], sf_idx)

            for d in directions:
                tid = f"{layout_slug}-{d.lower()}"
                # Ensure unique ID even if two loops accidentally collided on label
                if any(e["id"] == tid for e in index_entries):
                    tid = f"{slug}-l{li + 1}-{d.lower()}"

                name = f"{f['venue']}{layout_suffix} ({d})"
                short_name = f"{short_base} {d}"
                track_obj = make_track_json(tid, name, short_name, f["venue"], f["cityState"], d, list(rotated))

                rel_file = f"tracks/{tid}.json"
                with open(os.path.join(TRACKS_DIR, f"{tid}.json"), "w") as out:
                    json.dump(track_obj, out, separators=(",", ":"))

                cl = track_obj["centerline"]
                center = {
                    "latitude": round(sum(p["latitude"] for p in cl) / len(cl), 6),
                    "longitude": round(sum(p["longitude"] for p in cl) / len(cl), 6),
                }
                index_entries.append({
                    "id": tid,
                    "name": name,
                    "shortName": short_name,
                    "venue": f["venue"],
                    "cityState": f["cityState"],
                    "state": f["state"],
                    "country": "USA",
                    "direction": d,
                    "lengthMeters": track_obj["lengthMeters"],
                    "sectorCount": len(track_obj["sectorGates"]) + 1,
                    "center": center,
                    "version": 1,
                    "file": rel_file,
                    "verificationStatus": sf_source,
                })
                all_tracks.append(track_obj)
                print(
                    f"[OK]   {tid:34s} {track_obj['lengthMeters']/1609.344:5.2f} mi  "
                    f"pts={len(cl):3d}  src={cand['source']:14s} sf={sf_source}"
                )

    # Sort index alphabetically by state -> venue -> id
    index_entries.sort(key=lambda e: (e["state"], e["venue"].lower(), e["id"]))
    index = {
        "schemaVersion": 1,
        "catalogVersion": 1,
        "updatedAt": today,
        "attribution": "Track geometry © OpenStreetMap contributors (ODbL). Start/finish & sector gates for non-verified entries are inferred from pit lane or longest straightaway and can be adjusted in CleanLap.",
        "trackCount": len(index_entries),
        "venueCount": len({e["venue"] for e in index_entries}),
        "tracks": index_entries,
    }
    with open(os.path.join(BASE_DIR, "index.json"), "w") as out:
        json.dump(index, out, indent=2)

    total_bytes = sum(os.path.getsize(os.path.join(TRACKS_DIR, fn)) for fn in os.listdir(TRACKS_DIR) if fn.endswith(".json"))
    idx_bytes = os.path.getsize(os.path.join(BASE_DIR, "index.json"))
    print("\n=== SUMMARY ===")
    print(f"Venues built: {len({e['venue'] for e in index_entries})}  (TX seeded: 4, US extracted: {built_facs})")
    print(f"Layouts built: {len(index_entries)}")
    print(f"Missing ({len(missing)}): {missing}")
    print(f"index.json: {idx_bytes:,} bytes ({idx_bytes/1024:.1f} KB)")
    print(f"tracks/*.json total: {total_bytes:,} bytes ({total_bytes/1024/1024:.2f} MB)")


if __name__ == "__main__":
    main()
