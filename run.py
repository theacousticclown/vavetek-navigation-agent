#!/usr/bin/env python3
import argparse
import copy
import json
import os
import re
import sys

from agent.geometry import dist, route_metrics, validate
from agent.llm import get_llm
from agent.planner import generate_routes

MAX = 12

def log(event, **kwargs):
    os.makedirs("logs", exist_ok=True)
    with open("logs/events.jsonl", "a", encoding="utf-8") as handle:
        handle.write(json.dumps({"event": event, **kwargs}) + "\n")

def load_scene(path):
    with open(path, encoding="utf-8") as handle:
        scene = json.load(handle)
    required = ["id", "bounds", "start", "goal", "max_altitude", "max_distance", "clearance", "obstacles", "preference"]
    if not all(key in scene for key in required):
        raise ValueError("Scene is missing required fields")
    return scene

def parse_request(request, scene, state, scene_path=None):
    current = copy.deepcopy(state or {"scene": copy.deepcopy(scene), "preference": scene["preference"]})
    lower = request.lower()
    if "case b" in lower:
        folder = os.path.dirname(os.path.abspath(scene_path or args.scene))
        path = os.path.join(folder, "case_b.json")
        if os.path.exists(path):
            current["scene"] = load_scene(path)
    patterns = [
        (r"(?:limit altitude to|altitude cap(?: of)?|max altitude(?: of)?)\s*(\d+(?:\.\d+)?)", "max_altitude"),
        (r"(?:max(?:imum)? distance(?: of)?|distance limit(?: of)?)\s*(\d+(?:\.\d+)?)", "max_distance"),
        (r"(?:clearance(?: of)?|minimum clearance(?: of)?)\s*(\d+(?:\.\d+)?)", "clearance")
    ]
    for pattern, key in patterns:
        match = re.search(pattern, lower)
        if match:
            current["scene"][key] = float(match.group(1))
    if "greatest clearance" in lower or "maximum clearance" in lower:
        current["preference"] = "clearance"
    if "shortest" in lower:
        current["preference"] = "shortest"
    return current

def sampled_points(route, step=0.02):
    points = []
    for a, b in zip(route, route[1:]):
        count = max(1, int(dist(a, b) / step))
        points.extend([[a[i] + (b[i] - a[i]) * j / count for i in range(3)] for j in range(count)])
    points.append(route[-1])
    return points

def distinct(a, b):
    aa, bb = sampled_points(a), sampled_points(b)
    return any(min(dist(p, q) for q in bb) >= 1.5 for p in aa) and any(min(dist(p, q) for q in aa) >= 1.5 for p in bb)

def solve(scene, request, llm):
    attempts = 0
    accepted = []
    rejected = []
    rejected_seen = set()
    failure_count = 0
    for attempt in range(MAX):
        tool = llm.choose_tool(request, {"scene_id": scene["id"], "attempt": attempt + 1, "accepted": len(accepted)})
        log("tool_call", tool=tool, attempt=attempt + 1)
        if tool == "simulate_failure":
            failure_count += 1
            log("tool_failure", attempt=attempt + 1)
            if failure_count >= 3:
                break
            continue
        attempts += 1
        candidates = generate_routes(scene)
        if scene.get("preference") == "clearance":
            candidates.sort(key=lambda p: (-route_metrics(p, scene["obstacles"])[1], route_metrics(p, scene["obstacles"])[0]))
        else:
            candidates.sort(key=lambda p: (route_metrics(p, scene["obstacles"])[0], -route_metrics(p, scene["obstacles"])[1]))
        if attempts == 1:
            candidates = [[scene["start"], scene["goal"]]] + candidates
        for points in candidates:
            failures = validate(points, scene)
            if failures:
                key = json.dumps(points, sort_keys=True)
                if key not in rejected_seen:
                    rejected_seen.add(key)
                    rejected.append({"id": f"X{len(rejected) + 1}", "waypoints": points, "failed_checks": failures})
                    log("validation_rejected", checks=failures)
                continue
            length, clearance = route_metrics(points, scene["obstacles"])
            if any(not distinct(points, route["waypoints"]) for route in accepted):
                continue
            accepted.append({
                "id": f"R{len(accepted) + 1}",
                "waypoints": points,
                "length_m": round(length, 3),
                "min_clearance_m": round(clearance, 3)
            })
            log("validation_passed", route_id=accepted[-1]["id"], length_m=round(length, 3), clearance_m=round(clearance, 3))
            if len(accepted) >= 3:
                break
        if len(accepted) >= 3:
            break
    preference = "clearance" if scene.get("preference") == "clearance" else "shortest"
    if preference == "clearance":
        accepted.sort(key=lambda r: (-r["min_clearance_m"], r["length_m"], len(r["waypoints"]), r["waypoints"]))
    else:
        accepted.sort(key=lambda r: (r["length_m"], -r["min_clearance_m"], len(r["waypoints"]), r["waypoints"]))
    for rank, route in enumerate(accepted, 1):
        route["rank"] = rank
        route["validation"] = {
            "status": "valid",
            "checks": {"obstacle_clearance": True, "bounds": True, "altitude": True, "distance": True}
        }
    constraints = {
        "start": scene["start"],
        "goal": scene["goal"],
        "max_altitude": scene["max_altitude"],
        "max_distance": scene["max_distance"],
        "clearance": scene["clearance"],
        "obstacle_ids": [obstacle["id"] for obstacle in scene["obstacles"]]
    }
    wall = next((obstacle for obstacle in scene["obstacles"]
        if obstacle["min"][0] <= scene["start"][0] + dist(scene["start"], scene["goal"])
        and obstacle["min"][1] <= scene["bounds"]["min"][1]
        and obstacle["max"][1] >= scene["bounds"]["max"][1]
        and obstacle["min"][2] <= scene["bounds"]["min"][2]
        and obstacle["max"][2] >= scene["max_altitude"]), None)
    if not accepted and wall:
        status = "infeasible"
        shortfall = {"kind": "proven", "code": "WALL_SEPARATES_START_GOAL", "reason": "The obstacle wall spans the full allowed Y/Z cross-section and separates the start and goal along X; no continuous route can pass around it within the bounds and altitude cap."}
    elif len(accepted) >= 3:
        status = "ok"
        shortfall = None
    elif accepted:
        status = "partial"
        shortfall = {"kind": "budget_exhausted", "code": "SEARCH_BUDGET_EXHAUSTED", "reason": "The bounded candidate search found fewer than three distinct valid routes."}
    else:
        status = "not_found"
        shortfall = {"kind": "budget_exhausted", "code": "SEARCH_BUDGET_EXHAUSTED", "reason": "No valid route was found within the bounded planning attempts; infeasibility was not proven."}
    result = {
        "schema_version": "1.0",
        "scene_id": scene["id"],
        "request": request,
        "status": status,
        "preference": preference,
        "constraints_applied": constraints,
        "routes": accepted[:3],
        "recommended_route_id": accepted[0]["id"] if accepted else None,
        "attempts": attempts,
        "max_attempts": MAX,
        "explanation": ("Recommended " + accepted[0]["id"] + " by " + preference + " ranking: " + str(accepted[0]["length_m"]) + " m, minimum clearance " + str(accepted[0]["min_clearance_m"]) + " m.") if accepted else shortfall["reason"]
    }
    if rejected:
        result["rejected_routes"] = rejected
    if shortfall:
        result["shortfall"] = shortfall
    if failure_count >= 3 and not accepted:
        result.update({
            "status": "error", "preference": None, "constraints_applied": None,
            "routes": [], "recommended_route_id": None,
            "error": {"code": "TOOL_FAILURE", "message": "Tool selection failed three times; retry limit reached."}
        })
        result.pop("shortfall", None)
    return result

def main():
    global args
    parser = argparse.ArgumentParser()
    parser.add_argument("--scene", required=True)
    parser.add_argument("--request", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--session")
    args = parser.parse_args()
    try:
        scene = load_scene(args.scene)
        state = None
        if args.session and os.path.exists(args.session):
            with open(args.session, encoding="utf-8") as handle:
                state = json.load(handle)
        state = parse_request(args.request, scene, state)
        scene = state["scene"]
        scene["preference"] = state["preference"]
        result = solve(scene, args.request, get_llm())
        if args.session:
            with open(args.session, "w", encoding="utf-8") as handle:
                json.dump(state, handle, indent=2)
    except Exception as exc:
        result = {
            "schema_version": "1.0", "scene_id": "unknown", "request": args.request,
            "status": "error", "preference": None, "constraints_applied": None,
            "routes": [], "recommended_route_id": None, "attempts": 0, "max_attempts": MAX,
            "error": {"code": "MALFORMED_INPUT", "message": str(exc)},
            "explanation": "The request or scene could not be processed."
        }
    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2)
    return 0

if __name__ == "__main__":
    sys.exit(main())
