from collections import defaultdict


def build_connection_graph(design):
    """
    Build a connectivity graph from the declared terminal-to-terminal links.

    This identifies connectivity only. It does not calculate electrical
    compatibility, voltage, current, protection or safety.
    """

    terminal_map = {
        terminal.terminal_id: terminal
        for terminal in design.terminals
    }

    parent = {terminal_id: terminal_id for terminal_id in terminal_map}
    rank = {terminal_id: 0 for terminal_id in terminal_map}

    def find(item):
        if parent[item] != item:
            parent[item] = find(parent[item])
        return parent[item]

    def union(first, second):
        root_first = find(first)
        root_second = find(second)

        if root_first == root_second:
            return

        if rank[root_first] < rank[root_second]:
            parent[root_first] = root_second
        elif rank[root_first] > rank[root_second]:
            parent[root_second] = root_first
        else:
            parent[root_second] = root_first
            rank[root_first] += 1

    connection_counts = defaultdict(int)
    edges = []

    for connection in design.connections:
        source = connection.from_terminal_id
        destination = connection.to_terminal_id

        union(source, destination)

        connection_counts[source] += 1
        connection_counts[destination] += 1

        edges.append({
            "connection_id": connection.connection_id,
            "from_terminal": source,
            "to_terminal": destination,
            "wire_number": connection.wire_number,
            "cross_section_mm2": connection.cross_section_mm2
        })

    grouped_nets = defaultdict(list)

    for terminal_id in terminal_map:
        grouped_nets[find(terminal_id)].append(terminal_id)

    nets = []

    for index, members in enumerate(grouped_nets.values(), start=1):
        if len(members) < 2:
            continue

        nets.append({
            "net_id": f"NET-{index:03d}",
            "terminals": sorted(members)
        })

    unconnected = []
    required_unconnected = []
    over_limit = []
    terminal_counts = []

    for terminal_id, terminal in terminal_map.items():
        count = connection_counts[terminal_id]

        terminal_counts.append({
            "terminal_id": terminal_id,
            "component_id": terminal.component_id,
            "terminal_name": terminal.terminal_name,
            "connection_count": count
        })

        if count == 0:
            unconnected.append(terminal_id)

            if terminal.required_connection:
                required_unconnected.append(terminal_id)

        if terminal.max_connections is not None:
            if count > terminal.max_connections:
                over_limit.append({
                    "terminal_id": terminal_id,
                    "actual_connections": count,
                    "maximum_allowed": terminal.max_connections
                })

    warnings = []

    if required_unconnected:
        warnings.append("One or more required terminals are unconnected.")

    if over_limit:
        warnings.append("One or more terminals exceed their declared connection limit.")

    return {
        "topology_status": (
            "review_required" if warnings else "no_topology_warnings"
        ),
        "terminal_count": len(terminal_map),
        "connection_count": len(edges),
        "connected_net_count": len(nets),
        "nets": nets,
        "edges": edges,
        "terminal_connection_counts": terminal_counts,
        "unconnected_terminals": sorted(unconnected),
        "required_unconnected_terminals": sorted(required_unconnected),
        "terminals_over_connection_limit": over_limit,
        "warnings": warnings,
        "engineering_review_required": True,
        "scope_note": (
            "Connectivity analysis only. Electrical compatibility, "
            "circuit correctness, ratings, protection and standards "
            "compliance require separate engineering validation."
        )
    }
