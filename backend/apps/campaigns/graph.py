"""Sequence graph validation and traversal (FR-SEQ-02/03, FR-CHN-06)."""
from . import content

NODE_TYPES = ("start", "email", "wait", "condition", "sms", "linkedin_task", "call_task", "end")
CONDITIONS = ("open", "click", "reply", "bounce")
MAX_NODES = 60


def index(graph):
    nodes = {n["id"]: n for n in graph.get("nodes", [])}
    out = {}
    for edge in graph.get("edges", []):
        out.setdefault(edge["source"], {})[edge.get("branch") or "next"] = edge["target"]
    return nodes, out


def next_node(graph, node_id, branch="next"):
    return index(graph)[1].get(node_id, {}).get(branch)


def email_options(data):
    """Variant list; the node's own content is variant A."""
    variants = data.get("variants") or []
    if not variants:
        return [("", data)]
    return [("A", data)] + [(str(v.get("key") or chr(66 + i))[:3], v) for i, v in enumerate(variants)]


def from_steps(steps):
    nodes = [{"id": "start", "type": "start", "data": {}, "position": {"x": 0, "y": 0}}]
    for i, step in enumerate(steps, 1):
        data = {k: v for k, v in step.items() if k != "type"}
        nodes.append({"id": f"n{i}", "type": step.get("type"), "data": data, "position": {"x": 0, "y": i * 120}})
    nodes.append({"id": "end", "type": "end", "data": {}, "position": {"x": 0, "y": (len(steps) + 1) * 120}})
    edges = [{"id": f"e{i}", "source": a["id"], "target": b["id"], "branch": None}
             for i, (a, b) in enumerate(zip(nodes, nodes[1:]))]
    return {"nodes": nodes, "edges": edges}


def shape_errors(graph):
    """Structural type checks so later code can trust ids and keys."""
    if not isinstance(graph, dict) or not isinstance(graph.get("nodes"), list) or not isinstance(
            graph.get("edges"), list):
        return ["The sequence needs a list of nodes and a list of edges."]
    if len(graph["nodes"]) > MAX_NODES or len(graph["edges"]) > MAX_NODES * 2:
        return [f"A sequence can have at most {MAX_NODES} steps."]
    for n in graph["nodes"]:
        if not (isinstance(n, dict) and isinstance(n.get("id"), str) and 0 < len(n["id"]) <= 40
                and n.get("type") in NODE_TYPES and isinstance(n.get("data", {}), dict)):
            return ["Every step needs an id and a known type."]
    for e in graph["edges"]:
        if not (isinstance(e, dict) and isinstance(e.get("source"), str) and isinstance(e.get("target"), str)
                and e.get("branch") in (None, "", "yes", "no")):
            return ["Every connection needs a source, a target and an optional yes/no branch."]
    return []


def _node_errors(node, track_opens, track_clicks):
    data, kind, nid = node.get("data", {}), node["type"], node["id"]
    if kind == "email":
        options = email_options(data)
        for key, option in options:
            if not isinstance(option, dict) or (not option.get("template_id") and not (
                    str(option.get("body") or "").strip())):
                yield f"Email step {nid}{' variant ' + key if key else ''} needs a message."
            else:
                unknown = content.unknown_fields(str(option.get("subject") or ""), str(option.get("body") or ""))
                if unknown:
                    yield f"Email step {nid} uses unknown merge fields: {', '.join(unknown)}."
    elif kind == "wait":
        days = data.get("days")
        if not isinstance(days, (int, float)) or not 0 < days <= 90:
            yield f"Wait step {nid} needs between 1 and 90 days."
    elif kind == "condition":
        on = data.get("on")
        if on not in CONDITIONS:
            yield f"Condition {nid} must check open, click, reply or bounce."
        elif (on == "open" and not track_opens) or (on == "click" and not track_clicks):
            yield f"Condition {nid} needs {on} tracking switched on."
    elif kind == "sms" and not str(data.get("body") or "").strip():
        yield f"SMS step {nid} needs a message."
    elif kind in ("linkedin_task", "call_task") and not str(data.get("title") or "").strip():
        yield f"Task step {nid} needs a title."


def validate(graph, *, track_opens=False, track_clicks=False):
    """All problems, in plain words. An empty list means the sequence can run."""
    errors = shape_errors(graph)
    if errors:
        return errors
    ids = [n["id"] for n in graph["nodes"]]
    if len(ids) != len(set(ids)):
        return ["Step ids must be unique."]
    nodes = {n["id"]: n for n in graph["nodes"]}
    starts = [n for n in graph["nodes"] if n["type"] == "start"]
    if len(starts) != 1:
        return ["A sequence needs exactly one start."]
    branches = {}
    for edge in graph["edges"]:
        if edge["source"] not in nodes or edge["target"] not in nodes:
            return ["A connection points to a step that does not exist."]
        branches.setdefault(edge["source"], []).append((edge.get("branch") or "next", edge["target"]))
    for node in graph["nodes"]:
        nid, kind = node["id"], node["type"]
        taken = sorted(b for b, _ in branches.get(nid, []))
        if kind == "condition":
            if taken != ["no", "yes"]:
                errors.append(f"Condition {nid} needs one yes and one no path.")
        elif kind == "end":
            if taken:
                errors.append("An end step cannot have a next step.")
        elif taken != ["next"]:
            errors.append(f"Step {nid} needs exactly one next step." if taken else f"Step {nid} has no exit.")
        errors += _node_errors(node, track_opens, track_clicks)
    if not any(n["type"] in ("email", "sms", "linkedin_task", "call_task") for n in graph["nodes"]):
        errors.append("Add at least one email or task step.")

    state, path_order = {}, []
    stack = [(starts[0]["id"], iter(branches.get(starts[0]["id"], [])))]
    state[starts[0]["id"]] = 1
    while stack:  # iterative DFS: finds cycles and reachability
        nid, children = stack[-1]
        child = next(children, None)
        if child is None:
            state[nid] = 2
            path_order.append(nid)
            stack.pop()
        elif state.get(child[1]) == 1:
            errors.append(f"The sequence loops back to step {child[1]}.")
        elif child[1] not in state:
            state[child[1]] = 1
            stack.append((child[1], iter(branches.get(child[1], []))))
    errors += [f"Step {nid} cannot be reached from the start." for nid in ids if nid not in state]
    return list(dict.fromkeys(errors))
