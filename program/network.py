"""Small recurrent networks with inherited connections and local reward-modulated plasticity."""

from math import tanh


LEGACY_SENSORS = (-4, -3, -2, -1)
LEGACY_OUTPUTS = (0, 1, 2)
DANGER = -5
ESCAPE = -6
SENSORS = (*LEGACY_SENSORS, DANGER)
OUTPUTS = (*LEGACY_OUTPUTS, ESCAPE)
MAX_NEURONS = 9
MAX_LINKS = 64
BASE_CONNECTIONS = (
    (-0.07, -0.10, 0.00, 0.00, 0.32, -0.35, -0.15),
    (0.58, 0.36, 1.36, 0.00, -0.10, 0.32, -0.12),
    (0.00, 0.00, 0.00, 1.08, -0.08, -0.28, 0.29),
)
BASE_LINKS = [
    (source, target, weight)
    for target, row in zip(LEGACY_OUTPUTS, BASE_CONNECTIONS)
    for source, weight in zip((*LEGACY_SENSORS, *LEGACY_OUTPUTS), row)
]
RISK_LINKS = (
    (DANGER, ESCAPE, 2.08), (-4, ESCAPE, -0.30), (-3, ESCAPE, -0.16),
    (0, ESCAPE, -0.16), (1, ESCAPE, -0.21), (2, ESCAPE, -0.09),
    (ESCAPE, ESCAPE, 0.43), (DANGER, 0, -0.16), (DANGER, 1, -0.47),
    (ESCAPE, 1, -0.29), (ESCAPE, 2, -0.26),
)


def clip(value, low, high):
    return min(max(value, low), high)


def new_place_memory():
    # Six place cells form a separate, lifelong readout for food expectation.
    return {"weights": [0.0] * 6, "centers": [None] * 6, "available_after": [0.0] * 6}


def observe_place(memory, index, x, y, reward):
    weight = memory["weights"][index]
    # Delta rule on the active place cell. An unrewarded search is a weaker signal.
    rate = 0.36 if reward else 0.24
    memory["weights"][index] = weight + rate * (float(reward) - weight)
    if reward:
        memory["available_after"][index] = 0.0
        center = memory["centers"][index]
        memory["centers"][index] = ([x, y] if center is None else
                                    [center[0] + 0.32 * (x - center[0]),
                                     center[1] + 0.32 * (y - center[1])])


def preferred_place(memory, hours=None):
    weights = memory["weights"]
    eligible = range(len(weights))
    if hours is not None:
        eligible = (i for i in eligible if memory["available_after"][i] <= hours)
    best = max(eligible, key=weights.__getitem__, default=None)
    return best if best is not None and weights[best] >= 0.18 else None


def new_network(genome, activity=None):
    return {
        "nodes": list(genome["nodes"]),
        "links": [list(edge) for edge in genome["links"]],
        "birth_weights": [edge[2] for edge in genome["links"]],
        "activity": list(activity) if activity is not None else [0.26, 0.02, 0.10] + [0.0] * (len(genome["nodes"]) - 3),
        "trace": [0.0] * len(genome["links"]),
        "place_memory": new_place_memory(),
    }


def from_offsets(offsets, activity=None):
    genome = {
        "nodes": LEGACY_OUTPUTS,
        "links": [(a, b, base + offset) for (a, b, base), offset in zip(BASE_LINKS, offsets)],
    }
    return new_network(genome, activity)


def add_escape(network):
    """Extend an existing network without moving the IDs of its inherited neurons."""
    if ESCAPE in network["nodes"]:
        return network
    network["nodes"].append(ESCAPE)
    network["links"].extend(list(edge) for edge in RISK_LINKS)
    network["birth_weights"].extend(edge[2] for edge in RISK_LINKS)
    # Archived networks need their genome only.
    if "activity" in network:
        network["activity"].append(0.0)
        network["trace"].extend([0.0] * len(RISK_LINKS))
    return network


def snapshot(network):
    return {
        "nodes": list(network["nodes"]),
        "links": [list(edge) for edge in network["links"]],
        "birth_weights": list(network["birth_weights"]),
    }


def learned_edges(network):
    return sum(abs(edge[2] - born) > 1e-7 for edge, born in zip(network["links"], network["birth_weights"]))


def activate(network, readings, biases, action, forage_gate=1.0, escape_gate=0.0):
    nodes, links = network["nodes"], network["links"]
    previous = dict(zip(nodes, network["activity"]))
    values = {**dict(zip(SENSORS, readings)), **previous}
    drive = {node: -0.07 for node in nodes}
    drive.update(zip(OUTPUTS, biases))
    for source, target, weight in links:
        drive[target] += values[source] * weight
    current = {node: before + 0.26 * (max(0.0, tanh(drive[node])) - before)
               for node, before in previous.items()}
    network["activity"] = [current[node] for node in nodes]
    scores = (current[0], current[1] * forage_gate, current[2], current.get(ESCAPE, 0.0) * escape_gate)
    eligible = [0, 2]
    if forage_gate > 0:
        eligible.append(1)
    if escape_gate > 0 and ESCAPE in current:
        eligible.append(3)
    best = max(eligible, key=scores.__getitem__)
    if action not in eligible or scores[best] > scores[action] + 0.022:
        action = best
    for index, (source, target, _) in enumerate(links):
        gate = 1.0 if target == OUTPUTS[action] or target not in OUTPUTS else 0.07
        if target == 1:
            gate *= forage_gate
        if target == ESCAPE:
            gate *= escape_gate
        eligibility = values[source] * max(0.0, current[target] - 0.035) * gate
        network["trace"][index] = 0.85 * network["trace"][index] + 0.18 * eligibility
    return action


def adapt(network, signal, retention=1.0):
    for index, edge in enumerate(network["links"]):
        inherited = network["birth_weights"][index]
        learned = inherited + (edge[2] - inherited) * retention + 0.155 * signal * network["trace"][index]
        edge[2] = clip(learned, max(-2.2, inherited - 0.36), min(2.2, inherited + 0.36))


def _grow(nodes, links, random, allocate_node):
    if len(links) == MAX_LINKS:
        return None
    if len(nodes) < MAX_NEURONS and random() < 0.72:
        index = int(random() * len(links))
        source, target, weight = links.pop(index)
        node = allocate_node()
        nodes.append(node)
        links.extend(([source, node, 1.0], [node, target, weight]))
        return {"kind": "neuron", "node": node, "from": source, "to": target}
    existing = {(source, target) for source, target, _ in links}
    available = [(source, target) for source in (*SENSORS, *nodes) for target in nodes
                 if (source, target) not in existing]
    if not available:
        return None
    source, target = available[int(random() * len(available))]
    links.append([source, target, (2 * random() - 1) * 0.70])
    return {"kind": "link", "from": source, "to": target}


def inherit_network(first, second, chance, random, allocate_node, *, evolve_weights=True, evolve_topology=True):
    template, other = (first, second) if random() < 0.5 else (second, first)
    nodes = list(template["network"]["nodes"])
    lookup = {
        (source, target): (current, inherited)
        for (source, target, current), inherited in zip(other["network"]["links"], other["network"]["birth_weights"])
    }
    links, imprints = [], []
    for (source, target, current), inherited in zip(template["network"]["links"], template["network"]["birth_weights"]):
        weight, original, parent = current, inherited, template["id"]
        competing = lookup.get((source, target))
        if competing is not None and random() < 0.5:
            weight, original = competing
            parent = other["id"]
        links.append([source, target, weight])
        if abs(weight - original) > 1e-7:
            imprints.append([source, target, parent, original, weight])

    changes = {}
    if random() < chance and evolve_weights:
        index = int(random() * len(links))
        source, target, old = links[index]
        changed = clip(old + 0.38 * (2 * random() - 1), -2.2, 2.2)
        if changed != old:
            links[index][2] = changed
            changes["synapse"] = [source, target, round(old, 5), round(changed, 5)]
    if random() < 0.72 * chance and evolve_topology:
        growth = _grow(nodes, links, random, allocate_node)
        if growth is not None:
            changes["topology"] = growth
    surviving = {(source, target, weight) for source, target, weight in links}
    imprints = [item for item in imprints if (item[0], item[1], item[4]) in surviving]
    return new_network({"nodes": nodes, "links": links}), changes, imprints
