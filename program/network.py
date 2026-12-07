"""Recurrent networks with inherited connections and local reward-modulated plasticity."""

from math import tanh
from random import Random


HUNGER, FOOD, HUNGRY_NEAR_FOOD, NEIGHBORS = LEGACY_SENSORS = (-4, -3, -2, -1)
LEGACY_OUTPUTS = (0, 1, 2)
DANGER = -5
ESCAPE = -6
REFUGE = -7
HIDE = -8
CURIOSITY, SCHOOLING, BOLDNESS, EFFORT = -9, -10, -11, -12
AGILITY = -13
PASSING_SHARK = -14
REST, BURST, INSPECT = -15, -16, -17
RECOVERY, EXCITEMENT, INTEREST, STARTLE = -18, -19, -20, -21
SENSORS = (*LEGACY_SENSORS, DANGER)
WEATHER_SENSORS = (*SENSORS, REFUGE, CURIOSITY, SCHOOLING, BOLDNESS, EFFORT, AGILITY, PASSING_SHARK,
                   RECOVERY, EXCITEMENT, INTEREST, STARTLE)
OUTPUTS = (*LEGACY_OUTPUTS, ESCAPE)
WEATHER_OUTPUTS = (*OUTPUTS, HIDE, REST, BURST, INSPECT)
REST_ACTION, BURST_ACTION, INSPECT_ACTION = (WEATHER_OUTPUTS.index(node) for node in (REST, BURST, INSPECT))
MAX_NEURONS = 9
MAX_LINKS = 64
WEATHER_NEURONS = 64
WEATHER_LINKS = 600
# Reserve shared IDs for homologous neurons. Older hidden neurons have positive IDs.
WEATHER_HIDDEN = range(STARTLE - 1, STARTLE - 1 - (WEATHER_NEURONS - len(WEATHER_OUTPUTS)), -1)
WEATHER_CUES = (
    (CURIOSITY, INTEREST, AGILITY),
    (HUNGRY_NEAR_FOOD, FOOD, HUNGER),
    (NEIGHBORS, SCHOOLING, BOLDNESS),
    (DANGER, PASSING_SHARK, STARTLE),
    (REFUGE, DANGER, PASSING_SHARK),
    (RECOVERY, EFFORT, BOLDNESS),
    (EXCITEMENT, STARTLE, AGILITY),
    (INTEREST, CURIOSITY, SCHOOLING),
)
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
TRAIT_LINKS = (
    (CURIOSITY, 0, .52), (SCHOOLING, 2, .31),
    (BOLDNESS, ESCAPE, -.43), (BOLDNESS, HIDE, -.48),
    (EFFORT, 0, -.13), (EFFORT, 2, .14), (EFFORT, HIDE, .17),
    (AGILITY, 2, .11),
    (PASSING_SHARK, ESCAPE, 2.10), (PASSING_SHARK, HIDE, .91),
    (PASSING_SHARK, 0, -.27), (PASSING_SHARK, 2, .21),
)
BEHAVIOR_LINKS = (
    (RECOVERY, REST, 1.76), (DANGER, REST, -1.11), (STARTLE, REST, -1.42), (EXCITEMENT, REST, -.76),
    (INTEREST, REST, -.33), (REST, REST, .24),
    (EXCITEMENT, BURST, 1.88), (STARTLE, BURST, 2.10), (RECOVERY, BURST, -.22),
    (BOLDNESS, BURST, .18), (BURST, BURST, .14),
    (INTEREST, INSPECT, 2.12), (CURIOSITY, INSPECT, .24), (DANGER, INSPECT, -.49),
    (STARTLE, INSPECT, -1.54), (INSPECT, INSPECT, .15), (STARTLE, 0, -.67), (STARTLE, 2, -.65),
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


def add_weather(network):
    # Keep the existing escape motor as a dive. Give the castle its own motor.
    links = ((DANGER, HIDE, 1.24), (REFUGE, HIDE, 1.24), (-4, HIDE, -0.55),
             (-3, HIDE, -0.34), (HIDE, HIDE, 0.30), (REFUGE, ESCAPE, -0.34))
    network["nodes"].append(HIDE)
    network["links"].extend(list(edge) for edge in links)
    network["birth_weights"].extend(edge[2] for edge in links)
    network["activity"].append(0.0)
    network["trace"].extend([0.0] * len(links))
    connect_traits(network)
    connect_behavior(network)


def connect_traits(network):
    # Upgrade current and archived genomes without changing their previous weights or neuron IDs.
    # Splitting an edge by mutation preserves its source. That makes this check valid for descendants.
    sources = {source for source, _, _ in network["links"]}
    missing = [edge for edge in TRAIT_LINKS if edge[0] not in sources]
    network["links"].extend(list(edge) for edge in missing)
    network["birth_weights"].extend(weight for _, _, weight in missing)
    if "trace" in network:
        network["trace"].extend([0.0] * len(missing))


def connect_behavior(network):
    if REST in network["nodes"]:
        return
    network["nodes"].extend((REST, BURST, INSPECT))
    network["links"].extend(list(edge) for edge in BEHAVIOR_LINKS)
    network["birth_weights"].extend(weight for _, _, weight in BEHAVIOR_LINKS)
    if "activity" in network:
        network["activity"].extend((0.0, 0.0, 0.0))
        network["trace"].extend([0.0] * len(BEHAVIOR_LINKS))


def expand_weather(network, seed, fish_id):
    """Append a sparse recurrent circuit without replacing any learned state."""
    nodes, links = network["nodes"], network["links"]
    if len(nodes) == WEATHER_NEURONS and len(links) == WEATHER_LINKS:
        return
    new_nodes = WEATHER_HIDDEN[:WEATHER_NEURONS - len(nodes)]
    # Founders start with matching routes for crossover, with individual weights.
    weights = Random(f"{seed}:{fish_id}")
    topology = Random(64_600)
    added = []
    for index, node in enumerate(new_nodes):
        motor_index = index % len(WEATHER_OUTPUTS)
        cues = WEATHER_CUES[motor_index]
        primary = (index // len(WEATHER_OUTPUTS)) % len(cues)
        added.extend((
            [cues[primary], node, weights.uniform(.32, .62)],
            [cues[(primary + 1) % len(cues)], node, weights.uniform(-.18, .24)],
            [node, node, weights.uniform(.18, .35)],
            [node, WEATHER_OUTPUTS[motor_index], weights.uniform(-.10, .10)],
        ))
    nodes.extend(new_nodes)
    occupied = {(source, target) for source, target, _ in (*links, *added)}
    available = [(source, target) for target in new_nodes for source in (*WEATHER_SENSORS, *nodes)
                 if (source, target) not in occupied]
    for source, target in topology.sample(available, WEATHER_LINKS - len(links) - len(added)):
        added.append([source, target, weights.uniform(-.16, .16)])
    links.extend(added)
    network["birth_weights"].extend(weight for _, _, weight in added)
    if "activity" in network:
        network["activity"].extend([0.0] * len(new_nodes))
        network["trace"].extend([0.0] * len(added))


def snapshot(network):
    return {
        "nodes": list(network["nodes"]),
        "links": [list(edge) for edge in network["links"]],
        "birth_weights": list(network["birth_weights"]),
    }


def learned_edges(network):
    return sum(abs(edge[2] - born) > 1e-7 for edge, born in zip(network["links"], network["birth_weights"]))


def activate(network, readings, biases, action, forage_gate=1.0, escape_gate=0.0, *,
             shelter_gate=None, behavior_gates=None):
    nodes, links = network["nodes"], network["links"]
    outputs = OUTPUTS if shelter_gate is None else WEATHER_OUTPUTS
    sensors = SENSORS if shelter_gate is None else WEATHER_SENSORS
    gates = {1: forage_gate, ESCAPE: escape_gate}
    if shelter_gate is not None:
        gates[HIDE] = shelter_gate
        gates.update(zip((REST, BURST, INSPECT), behavior_gates or (0, 0, 0)))
    previous = dict(zip(nodes, network["activity"]))
    values = {**dict(zip(sensors, readings)), **previous}
    drive = {node: -0.07 for node in nodes}
    drive.update(zip(outputs, biases))
    for source, target, weight in links:
        drive[target] += values[source] * weight
    current = {node: before + (0.62 if node == BURST and values.get(STARTLE, 0) > .35 else 0.26)
               * (max(0.0, tanh(drive[node])) - before)
               for node, before in previous.items()}
    network["activity"] = [current[node] for node in nodes]
    eligible = [index for index in (0, 2, 1, 3, 4, REST_ACTION, BURST_ACTION, INSPECT_ACTION) if index < len(outputs)
                and outputs[index] in current and gates.get(outputs[index], 1.0) > 0]
    scores = {index: current[outputs[index]] * gates.get(outputs[index], 1.0) for index in eligible}
    best = max(eligible, key=scores.__getitem__)
    if action not in eligible or scores[best] > scores[action] + 0.022:
        action = best
    post_activity = {node: max(0.0, value - 0.035) for node, value in current.items()}
    credit = {node: (1.0 if node == outputs[action] or node not in outputs else 0.07) * gates.get(node, 1.0)
              for node in current}
    trace = network["trace"]
    for index, (source, target, _) in enumerate(links):
        eligibility = values[source] * post_activity[target] * credit[target]
        trace[index] = 0.85 * trace[index] + 0.18 * eligibility
    return action


def adapt(network, signal, retention=1.0):
    reward = 0.155 * signal
    if not reward:
        # With no reward, retention only moves a legal weight back toward its baseline.
        if retention != 1.0:
            for edge, inherited in zip(network["links"], network["birth_weights"]):
                if edge[2] != inherited:
                    edge[2] = inherited + (edge[2] - inherited) * retention
        return
    for edge, inherited, eligibility in zip(network["links"], network["birth_weights"], network["trace"]):
        learned = inherited + (edge[2] - inherited) * retention + reward * eligibility
        below, above = inherited - 0.36, inherited + 0.36
        if learned < below or learned < -2.2:
            learned = max(-2.2, below)
        elif learned > above or learned > 2.2:
            learned = min(2.2, above)
        edge[2] = learned


def _grow(nodes, links, random, allocate_node):
    weather = HIDE in nodes
    limit = MAX_LINKS + len(TRAIT_LINKS) + len(BEHAVIOR_LINKS) if weather else MAX_LINKS
    if len(links) >= limit:
        return None
    if len(nodes) < MAX_NEURONS + (3 if weather else 0) and random() < 0.72:
        index = int(random() * len(links))
        source, target, weight = links.pop(index)
        node = allocate_node()
        nodes.append(node)
        links.extend(([source, node, 1.0], [node, target, weight]))
        return {"kind": "neuron", "node": node, "from": source, "to": target}
    existing = {(source, target) for source, target, _ in links}
    sensors = WEATHER_SENSORS if weather else SENSORS
    available = [(source, target) for source in (*sensors, *nodes) for target in nodes
                 if (source, target) not in existing]
    if not available:
        return None
    source, target = available[int(random() * len(available))]
    links.append([source, target, (2 * random() - 1) * 0.70])
    return {"kind": "link", "from": source, "to": target}


def _rewire_weather(nodes, links, random, changed_edge):
    # Replace an interneuron input while preserving every motor route and sensory anchor.
    hidden = [node for node in nodes if node in WEATHER_HIDDEN]
    candidates = [i for i, (source, target, _) in enumerate(links)
                  if source in WEATHER_HIDDEN and target in WEATHER_HIDDEN and source != target
                  and (source, target) != changed_edge]
    if not candidates:
        return None
    index = candidates[int(random() * len(candidates))]
    old_source, target, _ = links[index]
    connected = {source for source, end, _ in links if end == target}
    alternatives = [source for source in hidden if source != target and source not in connected]
    if not alternatives:
        return None
    source = alternatives[int(random() * len(alternatives))]
    links[index] = [source, target, (2 * random() - 1) * .32]
    return {"kind": "rewire", "from": source, "to": target, "old_from": old_source}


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
    changed_edge = None
    if random() < chance and evolve_weights:
        index = int(random() * len(links))
        source, target, old = links[index]
        changed = clip(old + 0.38 * (2 * random() - 1), -2.2, 2.2)
        if changed != old:
            links[index][2] = changed
            changed_edge = source, target
            changes["synapse"] = [source, target, round(old, 5), round(changed, 5)]
    if random() < 0.72 * chance and evolve_topology:
        if HIDE in nodes and len(nodes) == WEATHER_NEURONS:
            growth = _rewire_weather(nodes, links, random, changed_edge)
        else:
            growth = _grow(nodes, links, random, allocate_node)
        if growth is not None:
            changes["topology"] = growth
    surviving = {(source, target, weight) for source, target, weight in links}
    imprints = [item for item in imprints if (item[0], item[1], item[4]) in surviving]
    return new_network({"nodes": nodes, "links": links}), changes, imprints
