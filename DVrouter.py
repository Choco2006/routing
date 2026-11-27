####################################################
# DVrouter.py
# Name: tran huu minh tri
# HUID: 24022748
#####################################################

import json
from packet import Packet
from router import Router


class DVrouter(Router):
    INF = 16

    def __init__(self, addr, heartbeat_time):
        Router.__init__(self, addr)
        self.heartbeat_time = heartbeat_time
        self.last_time = 0
        self.interfaces = {}
        self.neighbor_tables = {}
        self.routes = {self.addr: (0, None)}

    def _update_table(self):
        new_routes = {self.addr: (0, None)}

        for p, (peer, w) in self.interfaces.items():
            if w < self.INF:
                if peer not in new_routes or w < new_routes[peer][0]:
                    new_routes[peer] = (w, p)

        for p, (peer, w) in self.interfaces.items():
            adv_map = self.neighbor_tables.get(peer)
            if not adv_map:
                continue
            for dst, adv_cost in adv_map.items():
                if dst == self.addr:
                    continue
                total = w + adv_cost
                if total < self.INF:
                    if dst not in new_routes or total < new_routes[dst][0]:
                        new_routes[dst] = (total, p)

        changed = new_routes != self.routes
        self.routes = new_routes
        return changed

    def _send_updates(self):
        for p, (peer, _) in self.interfaces.items():
            payload = []
            for dst, (cost, egress) in self.routes.items():
                advertised = self.INF if (dst != self.addr and egress == p) else cost
                payload.append([dst, advertised])
            msg = Packet(Packet.ROUTING, self.addr, peer, json.dumps(payload))
            self.send(p, msg)

    def handle_packet(self, port, packet):
        if packet.is_traceroute:
            entry = self.routes.get(packet.dst_addr)
            if entry and entry[1] is not None:
                self.send(entry[1], packet)
            return

        if port not in self.interfaces:
            return

        raw_list = json.loads(packet.content)
        parsed_dv = {item[0]: item[1] for item in raw_list}
        src = packet.src_addr

        if self.neighbor_tables.get(src) != parsed_dv:
            self.neighbor_tables[src] = parsed_dv
            if self._update_table():
                self._send_updates()

    def handle_new_link(self, port, endpoint, cost):
        self.interfaces[port] = (endpoint, cost)
        self._update_table()
        self._send_updates()

    def handle_remove_link(self, port):
        removed = self.interfaces.pop(port, None)
        if removed:
            peer = removed[0]
            if not any(info[0] == peer for info in self.interfaces.values()):
                self.neighbor_tables.pop(peer, None)
        if self._update_table():
            self._send_updates()

    def handle_time(self, time_ms):
        if time_ms - self.last_time >= self.heartbeat_time:
            self.last_time = time_ms
            self._send_updates()

    def __repr__(self):
        return f"DVrouter({self.addr})"