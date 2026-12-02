"""Solve a cube in CFOP stages using bidirectional BFS or A*.

Cross solves the yellow edges, F2L completes the first two layers,
OLL orients the white stickers, and PLL places the last-layer pieces.
Each stage searches the sticker positions needed for its own goal.
"""
from functools import lru_cache
from collections import deque
from heapq import heappop, heappush
from math import inf


def inverse(moves):
    # Undo the last turn first. A half turn is its own inverse.
    return tuple(m if m.endswith('2') else m[:-1] if m.endswith("'")
                 else m + "'" for m in reversed(moves))


@lru_cache(maxsize=1)
def geometry():
    """Cache the sticker slots, piece coordinates, and face-turn permutations."""
    from Cube import RubiksCube
    # Each grid cell gets its own slot ID. Stickers on one cubie share a
    # 3D coordinate, so an edge has two slot IDs and a corner has three.
    stickers = [(f, r, c) for f in RubiksCube.FACE_COLORS
                for r in range(3) for c in range(3)]
    positions = [RubiksCube._3D_position(*s) for s in stickers]
    turns = {}
    for face in RubiksCube.FACE_LETTERS:
        for suffix in ('', "'", '2'):
            cube = RubiksCube()
            # Label the stickers with their starting slots, then use the
            # actual cube engine to find where each label lands.
            for i, (f, r, c) in enumerate(stickers):
                cube.faces[f][r][c] = i
            cube.turn(face + suffix)
            permutation = [0] * 54
            # permutation[source] gives the destination for that source slot.
            for dest, (f, r, c) in enumerate(stickers):
                permutation[cube.faces[f][r][c]] = dest
            turns[face + suffix] = tuple(permutation)
    return stickers, positions, turns


def algorithm(moves):
    # Compose the turns so search can apply a whole sequence with one lookup
    # per tracked sticker. Keep the original moves for reconstructing the path.
    turns = geometry()[2]
    permutation = tuple(range(54))
    for move in moves:
        permutation = tuple(turns[move][p] for p in permutation)
    return tuple(moves), permutation


def generators(sequences):
    # Include inverses so search can move through the graph in either
    # direction. Sequences with the same final permutation share one entry.
    result = {}
    for sequence in sequences:
        for moves in (tuple(sequence), inverse(sequence)):
            item = algorithm(moves)
            result[item[1]] = item
    return list(result.values())


def search(start, goal, actions, unordered=False):
    """Find a path between two stage states using bidirectional BFS."""
    def apply(state, permutation):
        state = tuple(permutation[p] for p in state)
        # OLL cares which slots are occupied, so sort them into a common order.
        return tuple(sorted(state)) if unordered else state

    if start == goal:
        return []
    # Index 0 searches from the start and index 1 from the goal. Each parent
    # dictionary also records which states that side has already visited.
    parents = [{start: None}, {goal: None}]
    fronts = [{start}, {goal}]
    while all(fronts):
        # Expand a whole layer from the side with fewer states waiting.
        side = 0 if len(fronts[0]) <= len(fronts[1]) else 1
        following = set()
        for state in fronts[side]:
            for moves, permutation in actions:
                new = apply(state, permutation)
                if new in parents[side]:
                    continue
                parents[side][new] = (state, moves)
                if new in parents[1 - side]:
                    # Walk both parent chains from the meeting state. Reverse
                    # the start-side chain, and invert each goal-side action
                    # to travel from the meeting state toward the goal.
                    paths = []
                    for direction in (0, 1):
                        path, node = [], new
                        while parents[direction][node] is not None:
                            previous, steps = parents[direction][node]
                            path.append(steps)
                            node = previous
                        paths.append(path)
                    return [move for steps in reversed(paths[0]) for move in steps] + [
                        move for steps in paths[1] for move in inverse(steps)]
                following.add(new)
                if sum(map(len, parents)) > 500_000:
                    raise RuntimeError('CFOP search limit reached; cube was not changed.')
        fronts[side] = following
    raise ValueError('Cube cannot be solved by this stage; check its sticker state.')


def sticker_distances(goal_slots, permutations):
    """Find the fewest actions from each reachable slot to a goal slot."""
    # Start at all acceptable goal slots. Each allowed action has an inverse,
    # so searching outward from the goals also gives distances back to them.
    distances = {slot: 0 for slot in goal_slots}
    queue = deque(goal_slots)
    while queue:
        slot = queue.popleft()
        for permutation in permutations:
            neighbor = permutation[slot]
            if neighbor in distances:
                continue

            distances[neighbor] = distances[slot] + 1
            queue.append(neighbor)
    return distances

def astar_search(start, goal, actions, unordered=False):
    """Find a path over the sticker slots tracked by this CFOP stage."""
    if start == goal:
        return[]

    permutations = [permutation for _, permutation in actions]

    if unordered:
        # OLL only cares that all white stickers face up. Every tracked
        # sticker can use the same table of distances to the top face.
        top_distances = sticker_distances(goal, permutations)

        def heuristic(state):
            return max(top_distances[slot] for slot in state)

    else:
        # Cross, F2L, and PLL require each sticker to reach its own goal slot.
        tables = [sticker_distances((slot,), permutations) for slot in goal]

        def heuristic(state):
            return max(table[slot] for table, slot in zip(tables, state))

    # The largest individual distance is a lower bound on solving the stage.
    # Adding the distances could count the same action multiple times,
    # since one turn or algorithm can move several stickers at once.
    # The heap pops the smallest estimated total cost first.
    frontier = [(heuristic(start), 0, start)]
    best_cost = {start: 0}
    parents = {}

    while frontier:
        _, cost, state = heappop(frontier)

        # Skip an old heap entry if we later found a cheaper route to its state.
        if cost != best_cost[state]:
            continue

        if state == goal:
            # Follow parent links backward, then reverse the action order
            # and flatten the actions into individual face turns for playback.
            path = []
            while state != start:
                state, moves = parents[state]
                path.append(moves)
            return [move for moves in reversed(path) for move in moves]

        for moves, permutation in actions:
            # Apply the whole action using its precomputed sticker permutation.
            neighbor = tuple(permutation[slot] for slot in state)
            if unordered:
                # In OLL, identical sets of white slots represent one state.
                neighbor = tuple(sorted(neighbor))

            # Match BFS's cost model. A multi-turn algorithm is one action.
            next_cost = cost + 1
            if next_cost >= best_cost.get(neighbor, float("inf")):
                continue

            best_cost[neighbor] = next_cost
            parents[neighbor] = (state, moves)
            # A* uses f = g + h. Add actions used to the lower bound remaining.
            priority = next_cost + heuristic(neighbor)
            heappush(frontier, (priority, next_cost, neighbor))

            if len(best_cost) > 500_000:
                raise RuntimeError('CFOP A* search limit reached cube was not changed.')
    raise ValueError('Cube cannot be solved by this stage.')

def solve(cube, search_method="bfs"):
    """Return verified moves by CFOP stage for the current sticker layout."""
    if search_method == "bfs":
        find_moves = search
    elif search_method == "astar":
        find_moves = astar_search
    else:
        raise ValueError(f"Unknown search method: {search_method}")
    from Cube import RubiksCube
    stickers, positions, turns = geometry()
    # Group slots by cubie coordinate. A piece's colors identify it anywhere
    # on the cube. The yellow-red edge, for example, has its own yellow sticker.
    groups = {}
    for i, position in enumerate(positions):
        groups.setdefault(position, []).append(i)
    identities = {}
    # Build a reference from the solved face colors. The key combines the
    # whole piece's color set with the individual sticker's color.
    for group in groups.values():
        colors = frozenset(cube.FACE_COLORS[stickers[i][0]] for i in group)
        for i in group:
            identities[colors, cube.FACE_COLORS[stickers[i][0]]] = i
    # Read the live colors into state[solved_slot] = current_slot.
    # The locations of a piece's stickers encode its position and orientation.
    state = [None] * 54
    for group in groups.values():
        colors = frozenset(cube.faces[stickers[i][0]][stickers[i][1]][stickers[i][2]]
                           for i in group)
        for dest in group:
            f, r, c = stickers[dest]
            identity = identities.get((colors, cube.faces[f][r][c]))
            if identity is None or state[identity] is not None:
                raise ValueError('Invalid or duplicated cube pieces.')
            state[identity] = dest
    # The stage coordinates assume the original face centers and orientation.
    for i, (f, r, c) in enumerate(stickers):
        if r == c == 1 and state[i] != i:
            raise ValueError('Center colors must match the original cube orientation.')

    result = {}

    def stage(name, targets, actions, unordered=False):
        # Search over just the sticker IDs this stage needs. Their solved
        # slot IDs double as the goal positions.
        start = tuple(state[i] for i in targets)
        goal = tuple(targets)
        if unordered:
            start, goal = tuple(sorted(start)), tuple(sorted(goal))
        # Both searches see the same stage goal and allowed actions.
        moves = find_moves(start, goal, actions, unordered)
        # Update every sticker so the next stage sees the full effect of the moves.
        for move in moves:
            state[:] = [turns[move][p] for p in state]
        result[name] = moves

    # Cross targets both stickers on each of the four bottom edges. Solving
    # both stickers aligns the yellow cross with the side centers.
    cross = [i for i, (x, y, z) in enumerate(positions)
             if y == -1 and abs(x) + abs(z) == 1]
    stage('Cross (yellow)', cross, generators([(m,) for m in turns]))

    # F2L works on one corner and middle-layer edge at a time. A trigger
    # turns a side, shifts the upper layer, then undoes the side turn.
    triggers = [('U',), ('U2',)]
    for face in 'FRBL':
        for side in (face, face + "'"):
            for upper in ('U', "U'", 'U2'):
                triggers.append((side, upper, inverse((side,))[0]))
    actions = generators(triggers)
    protected = list(cross)
    for number, (x, z) in enumerate(((1, 1), (1, -1), (-1, -1), (-1, 1)), 1):
        # The corner and edge share x and z, with y at the bottom and middle.
        pair = [i for i, p in enumerate(positions) if p in ((x, -1, z), (x, 0, z))]
        # Check the net effect of each full action on the cross and the
        # pairs already solved. A turn inside the action may move them briefly.
        allowed = [(m, p) for m, p in actions if all(p[i] == i for i in protected)]
        stage(f'F2L pair {number}', pair, allowed)
        protected.extend(pair)

    # Rename the side turns around the top axis to use an algorithm from
    # four angles. The cube stays in its original orientation.
    def rotations(text):
        ring = 'FRBL'
        for offset in range(4):
            yield tuple(ring[(ring.index(m[0]) + offset) % 4] + m[1:]
                        if m[0] in ring else m for m in text.split())

    # OLL uses edge orientation and Sune sequences that preserve the first
    # two layers after each complete action. Any order of white stickers works.
    oll = [('U',), ('U2',)]
    for text in ("F R U R' U' F'", "R U R' U R U2 R'"):
        oll.extend(rotations(text))
    top = [i for i, (f, _, _) in enumerate(stickers) if f == 'Up']
    stage('OLL (orient last layer)', top, generators(oll), unordered=True)

    # PLL uses T and Ua permutations to move the oriented pieces. Track all
    # stickers at y == 1, including the side stickers on the upper layer.
    pll = [('U',), ('U2',)]
    for text in ("R U R' U' R' F R2 U' R' U' R U R' F'",
                 "R U' R U R U R U' R' U' R2"):
        pll.extend(rotations(text))
    last = [i for i, p in enumerate(positions) if p[1] == 1]
    stage('PLL (permute last layer)', last, generators(pll))
    if state != list(range(54)):
        raise ValueError('Invalid cube state: final verification failed.')
    # Replay the result on a separate cube to verify it with the same turn
    # logic used by the terminal. The caller can then animate the returned moves.
    working = RubiksCube()
    working.faces = {f: [row[:] for row in grid] for f, grid in cube.faces.items()}
    for moves in result.values():
        for move in moves:
            working.turn(move)
    if not working.is_solved():
        raise RuntimeError('CFOP solution verification failed.')
    return result
