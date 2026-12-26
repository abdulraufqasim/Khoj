"""A directed weighted multigraph stored as an adjacency list."""

from khoj.structures.hash_table import HashTable


class Edge:
    """One money transfer: source -> target."""

    __slots__ = ("source", "target", "amount", "timestamp", "txn_id")

    def __init__(self, source, target, amount, timestamp, txn_id):
        self.source = source
        self.target = target
        self.amount = amount
        self.timestamp = timestamp
        self.txn_id = txn_id


class _Vertex:
    """An account's two edge lists."""

    __slots__ = ("outgoing", "incoming")

    def __init__(self):
        self.outgoing = []
        self.incoming = []


class DirectedWeightedGraph:
    """Accounts are vertices and transfers are directed edges.

    Purpose: answer "who did this account pay?" and "who paid it?" quickly.

    How it works: our HashTable maps each account ID to its outgoing and
    incoming edge lists. If A pays B three times we keep three parallel edges,
    because each one has its own amount, time and transaction ID.

    Edges must be added oldest first (the loader sorts them). Every edge list
    is then already sorted by time, so outgoing_between can use binary search.

    Operations (V = vertices, E = edges, d = edges of the vertex asked about):
        add_vertex            O(1) average, O(V) worst
        add_edge              O(1) average, O(V) worst
        has_vertex            O(1) average, O(V) worst
        outgoing / incoming   O(1) average to get the list, O(d) to read it
        outgoing_between      O(log d + number of edges returned)
        vertices              O(V)
    The worst cases come from the HashTable (every key colliding).
    Space: O(V + E). An adjacency matrix would need O(V^2) and could not hold
    parallel edges in one cell.
    """

    def __init__(self):
        self._vertices = HashTable()
        self._edge_count = 0
        self._latest_timestamp = None

    def add_vertex(self, vertex_id):
        """Add a vertex. Adding one that already exists changes nothing."""
        self._get_or_create(vertex_id)

    def add_edge(self, source, target, amount, timestamp, txn_id):
        """Add one transfer, creating either vertex if it is new.

        Raises ValueError if it is older than an edge already added.
        """
        if self._latest_timestamp is not None and timestamp < self._latest_timestamp:
            raise ValueError("edges must be added in time order, oldest first")
        self._latest_timestamp = timestamp
        edge = Edge(source, target, amount, timestamp, txn_id)
        self._get_or_create(source).outgoing.append(edge)
        self._get_or_create(target).incoming.append(edge)
        self._edge_count += 1

    def has_vertex(self, vertex_id):
        return self._vertices.contains(vertex_id)

    def outgoing(self, vertex_id):
        """Return the list of edges leaving a vertex. Do not modify it."""
        vertex = self._vertices.get(vertex_id)
        return [] if vertex is None else vertex.outgoing

    def incoming(self, vertex_id):
        """Return the list of edges entering a vertex. Do not modify it."""
        vertex = self._vertices.get(vertex_id)
        return [] if vertex is None else vertex.incoming

    def outgoing_between(self, vertex_id, after, until):
        """Return outgoing edges with after < timestamp <= until."""
        edges = self.outgoing(vertex_id)
        # Binary search for the first edge later than `after`.
        low, high = 0, len(edges)
        while low < high:
            middle = (low + high) // 2
            if edges[middle].timestamp <= after:
                low = middle + 1
            else:
                high = middle
        end = low
        while end < len(edges) and edges[end].timestamp <= until:
            end += 1
        return edges[low:end]

    def vertices(self):
        """Yield every vertex ID (not sorted)."""
        for vertex_id in self._vertices:
            yield vertex_id

    def vertex_count(self):
        return len(self._vertices)

    def edge_count(self):
        return self._edge_count

    def _get_or_create(self, vertex_id):
        vertex = self._vertices.get(vertex_id)
        if vertex is None:
            vertex = _Vertex()
            self._vertices.put(vertex_id, vertex)
        return vertex
