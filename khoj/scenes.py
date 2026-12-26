"""Turns results the engine has already found into scenes for the 3D view.

A scene is a list of points (balls) and links (lines) with a short text. This
file decides WHAT is drawn and WHERE. dashboard/scene3d.html only turns and
draws it. Nothing is detected here.

Every position (x, y, z) lies roughly between -1 and 1, with y pointing up.
Links with step 0 move first, then step 1, and so on.
"""

from math import cos, pi, sin, sqrt

from khoj import config
from khoj.models import format_duration, format_money
from khoj.scoring import top_k
from khoj.tracing import trace_money

# Limits that keep a scene readable. The text always gives the full numbers.
PAYMENTS_SHOWN = 60
AROUND_A_FUNNEL = 12
LINKED_SHOWN = 12
BLACKLIST_SHOWN = 8
BARS_SHOWN = 8
TRAIL_HOPS = 3
TRAIL_PER_HOP = 10
WORDS_SHOWN = 6


class Scene:
    def __init__(self, title, text, found_with, legend):
        self.title = title
        self.text = text
        self.found_with = found_with  # the data structure or algorithm behind it
        self.legend = legend          # kind of point -> what it means
        self.points = []
        self.links = []
        self._index_of = {}           # name -> position in self.points

    def add_point(self, name, kind, position, label="", bar=False):
        """Add a ball. Adding the same name twice changes nothing."""
        if name not in self._index_of:
            self._index_of[name] = len(self.points)
            x, y, z = position
            self.points.append({"name": name, "kind": kind, "label": label, "bar": bar,
                                "x": round(x, 3), "y": round(y, 3), "z": round(z, 3)})

    def add_link(self, source, target, step=None, label=""):
        """Join two points. With step=None the link moves all the time."""
        self.links.append({"from": self._index_of[source], "to": self._index_of[target],
                           "step": step, "label": label})

    def as_data(self):
        return {"title": self.title, "text": self.text, "foundWith": self.found_with,
                "legend": self.legend, "points": self.points, "links": self.links}


def build_scenes(analysis):
    """Return the scenes as plain data. A scene with nothing to show is left out."""
    makers = (payments_scene, loop_scene, funnel_scene, linked_scene, blacklist_scene,
              score_scene, trail_scene, search_scene)
    return as_data([make(analysis) for make in makers])


def as_data(scenes):
    return [scene.as_data() for scene in scenes if scene is not None]


# --- One function per scene -----------------------------------------------
# A page can pass the loop, funnel, group, trail or accounts the user has chosen.
# Without one, the scene shows the first or the riskiest.

def payments_scene(analysis):
    """The newest payments, with their accounts spread over a globe."""
    seen = [t for t in analysis.dataset.transactions
            if analysis.can_see(t.sender_id) or analysis.can_see(t.receiver_id)]
    if not seen:
        return None
    newest = seen[-PAYMENTS_SHOWN:]
    names = sorted({t.sender_id for t in newest} | {t.receiver_id for t in newest})
    scene = Scene("Payments",
                  f"Every ball is an account and every moving dot is a payment. These are "
                  f"the newest {len(newest)} of {len(seen):,} payments.",
                  "Directed graph (adjacency list in a hash table)",
                  {"account": "Account", "suspect": "Flagged account"})
    for name, position in zip(names, globe(len(names))):
        flagged = analysis.risk_of.get(name) is not None
        scene.add_point(name, "suspect" if flagged else "account", position)
    for payment in newest:
        scene.add_link(payment.sender_id, payment.receiver_id)
    return scene


def loop_scene(analysis, cycle=None):
    cycles = analysis.detection.cycles
    if not cycles:
        return None
    cycle = cycle or cycles[0]
    scene = Scene("Loop",
                  f"Money leaves {cycle.accounts[0]}, passes through "
                  f"{len(cycle.accounts) - 1} more accounts and comes back in "
                  f"{format_duration(cycle.duration())}. Loops found: {len(cycles):,}.",
                  "Depth-first search with time and amount limits",
                  {"suspect": "Account in the loop"})
    for name, position in zip(cycle.accounts, ring(len(cycle.accounts), 1, 0)):
        scene.add_point(name, "suspect", position, label=name)
    for step, edge in enumerate(cycle.edges):
        scene.add_link(edge.source, edge.target, step, format_money(edge.amount))
    return scene


def funnel_scene(analysis, funnel=None):
    funnels = analysis.detection.funnels
    if not funnels:
        return None
    funnel = funnel or funnels[0]
    transfers = funnel_transfers(analysis.dataset.graph, funnel)
    money_in = [e for e in transfers if e.target == funnel.account]
    money_out = [e for e in transfers if e.source == funnel.account]
    senders = without_repeats(e.source for e in money_in)[:AROUND_A_FUNNEL]
    receivers = without_repeats(e.target for e in money_out)[:AROUND_A_FUNNEL]
    scene = Scene("Mule account",
                  f"{funnel.sender_count} senders pay {format_money(funnel.inflow)} into "
                  f"{funnel.account}, then {format_money(funnel.outflow)} leaves within "
                  f"{config.FUNNEL_OUTFLOW_HOURS} hours. Funnels found: {len(funnels):,}.",
                  "Two sliding windows, each built on a deque",
                  {"suspect": "Mule account", "account": "Sender (top) or receiver (bottom)"})
    scene.add_point(funnel.account, "suspect", (0, 0, 0), label=funnel.account)
    for name, position in zip(senders, ring(len(senders), 1, 0.85)):
        scene.add_point(name, "account", position, label=name)
    for name, position in zip(receivers, ring(len(receivers), 0.6, -0.85)):
        scene.add_point(name, "account", position, label=name)
    for edge in money_in:
        if edge.source in senders:
            scene.add_link(edge.source, edge.target, 0, format_money(edge.amount))
    for edge in money_out:
        if edge.target in receivers:
            scene.add_link(edge.source, edge.target, 1, format_money(edge.amount))
    return scene


def linked_scene(analysis, cluster=None):
    clusters = analysis.detection.clusters
    if not clusters:
        return None
    cluster = cluster or clusters[0]
    accounts = cluster.accounts[:LINKED_SHOWN]
    scene = Scene("Linked accounts",
                  f"{len(cluster.accounts)} accounts look separate, but they share a "
                  f"device or a SIM card. Linked groups found: {len(clusters):,}.",
                  "Union-find",
                  {"suspect": "Linked account", "device": "Shared device or SIM"})
    for name, position in zip(accounts, ring(len(accounts), 1, 0)):
        scene.add_point(name, "suspect", position, label=name)
    heights = spread(len(cluster.links), -0.6, 0.6)
    for (identifier, users), height in zip(cluster.links, heights):
        scene.add_point(identifier, "device", (0, height, 0), label=identifier)
        for name in users:
            if name in accounts:
                scene.add_link(identifier, name, 0)
    return scene


def blacklist_scene(analysis):
    flagged = without_repeats(flag.account_id for flag in analysis.detection.blacklist_flags)
    if not flagged:
        return None
    scene = Scene("Blacklist",
                  f"Khoj looks up every account, device and SIM in the blacklist. "
                  f"Accounts with a match: {len(flagged):,}.",
                  "Hash table (one quick lookup per check)",
                  {"bad": "Blacklist", "device": "Listed device or SIM",
                   "suspect": "Account with a match"})
    scene.add_point("Blacklist", "bad", (0, 0, 0), label="Blacklist")
    shown = flagged[:BLACKLIST_SHOWN]
    inner = ring(len(shown), 0.55, 0.3)
    outer = ring(len(shown), 1.05, -0.3)
    for name, near, far in zip(shown, inner, outer):
        scene.add_point(name, "suspect", far, label=name)
        account = analysis.dataset.accounts.get(name)
        owned = [("device", account.device_id), ("phone", account.phone_id)] if account else []
        for entry in owned:
            if entry in analysis.dataset.blacklist:
                identifier = " ".join(entry)
                scene.add_point(identifier, "device", near, label=identifier)
                scene.add_link("Blacklist", identifier, 0)
                scene.add_link(identifier, name, 1)
        if ("account", name) in analysis.dataset.blacklist:
            scene.add_link("Blacklist", name, 0)
    return scene


def score_scene(analysis):
    if not analysis.risks:
        return None
    ranked = top_k(analysis.risks, BARS_SHOWN)
    weights = ", ".join(f"{name} {weight}" for name, weight in
                        zip(("loop", "blacklist", "funnel", "linked"),
                            (weight for _, weight in config.SIGNAL_WEIGHTS)))
    scene = Scene("Risk score",
                  f"Each pattern adds points ({weights}), up to {config.MAX_SCORE}. "
                  f"Taller means riskier. These are the top {len(ranked)} accounts.",
                  "Min-heap that keeps only the top accounts",
                  {"high": "High risk", "medium": "Medium risk", "low": "Low risk"})
    for risk, (x, _, z) in zip(ranked, ring(len(ranked), 0.95, 0)):
        height = -0.8 + 1.6 * risk.score / config.MAX_SCORE
        scene.add_point(risk.account_id, risk.level().lower(), (x, height, z),
                        label=f"{risk.account_id}: {risk.score}", bar=True)
    return scene


def riskiest_trail(analysis):
    """Follow the riskiest account's money from its latest flagged pattern."""
    risk = top_k(analysis.risks, 1)[0]
    since = max((flag.since for flag in risk.flags if flag.since is not None), default=None)
    return trace_money(analysis.dataset.graph, risk.account_id, TRAIL_HOPS, since)


def trail_scene(analysis, trail=None):
    """Each hop is one layer further right."""
    if trail is None:
        if not analysis.risks:
            return None
        trail = riskiest_trail(analysis)
    reached = [step for step in trail.reached if can_see_path(analysis, step)]
    if not reached:
        return None
    hops = max(step.hops for step in reached)
    layers = [[step for step in reached if step.hops == hop][:TRAIL_PER_HOP]
              for hop in range(1, hops + 1)]
    scene = Scene("Money trail",
                  f"Starting at {trail.origin}, the money reaches {len(reached):,} accounts. "
                  f"Hops needed: {hops}. Ordinary payments are included.",
                  "Breadth-first search with a deque",
                  {"suspect": "Start", "account": "Account the money reached"})
    scene.add_point(trail.origin, "suspect", (-1.1, 0, 0), label=trail.origin)
    for hop, layer in enumerate(layers, start=1):
        # The ring is turned on its side, so that the layers stand one behind the other.
        for step, (a, _, b) in zip(layer, ring(len(layer), 0.25 + 0.55 * hop / hops, 0)):
            scene.add_point(step.account, "account", (-1.1 + 2.2 * hop / hops, a, b),
                            label=step.account)
    drawn = {point["name"] for point in scene.points}
    for layer in layers:
        for step in layer:
            if step.parent.account in drawn:
                scene.add_link(step.parent.account, step.account, step.hops - 1,
                               format_money(step.edge.amount))
    return scene


def search_scene(analysis, words=None):
    """Some account IDs as a prefix tree, growing downwards."""
    if words is None:
        words = [risk.account_id for risk in top_k(analysis.risks, WORDS_SHOWN)]
    words = sorted(words[:WORDS_SHOWN]) or analysis.trie.autocomplete("ACC", WORDS_SHOWN)
    if not words:
        return None
    scene = Scene("Account search",
                  "Account IDs that begin the same way share one path. Typing one more "
                  "character moves one step down, so the search never reads the whole list.",
                  "Trie (prefix tree)",
                  {"account": "One character", "suspect": "Complete account ID"})
    places = dict(zip(words, ring(len(words), 1, 0)))
    length = max(len(word) for word in words)
    start = len("ACC")  # every ID begins like this, so draw it as one ball
    for end in range(start, length + 1):
        for word in words:
            if end > len(word):
                continue
            prefix = word[:end]
            # A shared ball sits in the middle of the words below it.
            below = [places[other] for other in words if other.startswith(prefix)]
            x = sum(place[0] for place in below) / len(below)
            z = sum(place[2] for place in below) / len(below)
            y = 0.95 - 1.8 * (end - start) / max(1, length - start)
            is_new = prefix not in scene._index_of
            scene.add_point(prefix, "suspect" if prefix == word else "account", (x, y, z),
                            label=prefix if end == start or prefix == word else prefix[-1])
            if is_new and end > start:
                scene.add_link(prefix[:-1], prefix, end - start - 1)
    return scene


# --- Helpers shared with the other pages ----------------------------------

def funnel_transfers(graph, funnel):
    """The transfers behind a funnel the engine has already found."""
    money_in = [edge for edge in graph.incoming(funnel.account)
                if funnel.start <= edge.timestamp <= funnel.end]
    money_out = graph.outgoing_between(
        funnel.account, funnel.end, funnel.end + config.FUNNEL_OUTFLOW_HOURS * 3600)
    return money_in + money_out


def can_see_path(analysis, step):
    """A limited employee sees a payment only if one side is their account."""
    return all(analysis.can_see(part.parent.account) or analysis.can_see(part.account)
               for part in step.path() if part.parent is not None)


# --- Positions ------------------------------------------------------------

def ring(count, radius, height):
    """Places spread evenly around a circle."""
    return [(radius * cos(2 * pi * i / count), height, radius * sin(2 * pi * i / count))
            for i in range(count)]


def globe(count):
    """Places spread evenly over a ball: walk down it while turning.

    Turning by the golden angle (about 137.5 degrees) each time stops the
    places from lining up.
    """
    golden_angle = pi * (3 - sqrt(5))
    places = []
    for i, height in enumerate(spread(count, -0.95, 0.95)):
        radius = sqrt(1 - height * height)
        places.append((radius * cos(golden_angle * i), height, radius * sin(golden_angle * i)))
    return places


def spread(count, low, high):
    """`count` numbers from low to high with equal gaps. One number sits halfway."""
    if count == 1:
        return [(low + high) / 2]
    return [low + (high - low) * i / (count - 1) for i in range(count)]


def without_repeats(names):
    return list(dict.fromkeys(names))  # a dict keeps the first-seen order
