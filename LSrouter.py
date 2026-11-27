####################################################
# LSrouter.py
# Name: tran huu minh tri
# HUID: 24022748
#####################################################

import json
from packet import Packet
from router import Router


class LSrouter(Router):
    def __init__(self, addr, heartbeat_time):
        Router.__init__(self, addr)
        self.heartbeat_time = heartbeat_time
        self.last_time = 0
        self.seq_map = {self.addr: 0}
        self.graph = {self.addr: {}}
        self.port_map = {}
        self.routing_table = {}

    def _refresh_local_state(self):
        self.seq_map[self.addr] += 1
        adj = {}
        for _, (peer, w) in self.port_map.items():
            if peer not in adj or w < adj[peer]:
                adj[peer] = w
        self.graph[self.addr] = adj

    def _compute_shortest_paths(self):
        direct_port = {}
        for p, (peer, w) in self.port_map.items():
            if peer not in direct_port or w < self.port_map[direct_port[peer]][1]:
                direct_port[peer] = p

        nodes = set(self.graph.keys())
        for adj in self.graph.values():
            nodes.update(adj.keys())

        dist = {n: float("inf") for n in nodes}
        prev = {}
        dist[self.addr] = 0
        unvisited = set(nodes)

        while unvisited:
            u = min(unvisited, key=lambda node: dist[node])
            unvisited.remove(u)
            if dist[u] == float("inf"):
                break

            for v, w in self.graph.get(u, {}).items():
                if v not in unvisited:
                    continue
                if v in self.graph and u not in self.graph[v]:
                    continue
                cand = dist[u] + w
                if cand < dist[v]:
                    dist[v] = cand
                    prev[v] = u

        table = {}
        for target, d in dist.items():
            if target == self.addr or d == float("inf"):
                continue
            hop = target
            while prev.get(hop) is not None and prev[hop] != self.addr:
                hop = prev[hop]
            if prev.get(hop) == self.addr and hop in direct_port:
                table[target] = direct_port[hop]

        self.routing_table = table

    def _broadcast_lsp(self):
        seq = self.seq_map[self.addr]
        edges = [[nbr, w] for nbr, w in self.graph[self.addr].items()]
        encoded = json.dumps([self.addr, seq, edges])
        for p, (peer, _) in self.port_map.items():
            self.send(p, Packet(Packet.ROUTING, self.addr, peer, encoded))

    def handle_packet(self, port, packet):
        if packet.is_traceroute:
            out_p = self.routing_table.get(packet.dst_addr)
            if out_p is not None:
                self.send(out_p, packet)
            return

        if port not in self.port_map:
            return

        origin, seq, edge_list = json.loads(packet.content)
        if origin == self.addr:
            return

        if seq > self.seq_map.get(origin, -1):
            self.seq_map[origin] = seq
            self.graph[origin] = {item[0]: item[1] for item in edge_list}
            self._compute_shortest_paths()
            for out_p, (peer, _) in self.port_map.items():
                if out_p != port:
                    self.send(out_p, Packet(Packet.ROUTING, self.addr, peer, packet.content))

    def handle_new_link(self, port, endpoint, cost):
        self.port_map[port] = (endpoint, cost)
        self._refresh_local_state()
        self._compute_shortest_paths()
        self._broadcast_lsp()

        for node, adj in self.graph.items():
            if node != self.addr:
                edges = [[nbr, w] for nbr, w in adj.items()]
                encoded = json.dumps([node, self.seq_map[node], edges])
                self.send(port, Packet(Packet.ROUTING, self.addr, endpoint, encoded))

    def handle_remove_link(self, port):
        self.port_map.pop(port, None)
        self._refresh_local_state()
        self._compute_shortest_paths()
        self._broadcast_lsp()

    def handle_time(self, time_ms):
        if time_ms - self.last_time >= self.heartbeat_time:
            self.last_time = time_ms
            self._broadcast_lsp()

    def __repr__(self):
        return f"LSrouter({self.addr})"