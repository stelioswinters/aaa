#!/usr/bin/env python3
"""Deterministic, display-free stress tests for all ArcadeBlock 1.9.15 cartridges."""
from __future__ import annotations

import argparse
import ast
import importlib.util
import math
import random
import sys
import types
from collections import deque
from pathlib import Path

LAUNCHER = Path(__file__).with_name("ArcadeBlock_1.9.15.py")


class HashableNamespace(types.SimpleNamespace):
    __hash__ = object.__hash__


EXPECTED_GAMES = {
    "blockablock.py", "cublock.py", "fluxablock.py", "fuseablock.py",
    "lockablock.py", "matchablock.py", "mergeablock.py", "mirrorblock.py",
    "popablock.py", "puzzleblock.py", "riskyblock.py", "slideablock.py",
    "stackablock.py", "wireblock.py",
}


def load_launcher():
    spec = importlib.util.spec_from_file_location("arcadeblock_stress_target", LAUNCHER)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load {LAUNCHER}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def parse_source(archive, filename):
    return archive.read(filename).decode("utf-8-sig")


def literals(tree):
    values = {}
    for node in tree.body:
        if isinstance(node, ast.Assign):
            try:
                value = ast.literal_eval(node.value)
            except (ValueError, TypeError, SyntaxError):
                continue
            for target in node.targets:
                if isinstance(target, ast.Name):
                    values[target.id] = value
                elif isinstance(target, (ast.Tuple, ast.List)) and isinstance(value, (tuple, list)):
                    if len(target.elts) == len(value):
                        for name, item in zip(target.elts, value):
                            if isinstance(name, ast.Name):
                                values[name.id] = item
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value is not None:
            try:
                values[node.target.id] = ast.literal_eval(node.value)
            except (ValueError, TypeError, SyntaxError):
                pass
    return values


def compile_nodes(tree, nodes, namespace):
    module = ast.Module(body=list(nodes), type_ignores=[])
    ast.fix_missing_locations(module)
    exec(compile(module, "<ArcadeBlock-stress>", "exec"), namespace, namespace)
    return namespace


def functions(source, names, extra=None):
    tree = ast.parse(source)
    found = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]
    if {n.name for n in found} != set(names):
        missing = sorted(set(names) - {n.name for n in found})
        raise AssertionError("Missing functions: " + ", ".join(missing))
    ns = literals(tree)
    ns.update({"math": math, "random": random, "deque": deque})
    if extra:
        ns.update(extra)
    return compile_nodes(tree, found, ns)


def class_methods(source, class_name, names, extra=None):
    tree = ast.parse(source)
    source_class = next((n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == class_name), None)
    if source_class is None:
        raise AssertionError(f"Missing class {class_name}")
    found = [n for n in source_class.body if isinstance(n, ast.FunctionDef) and n.name in names]
    if {n.name for n in found} != set(names):
        missing = sorted(set(names) - {n.name for n in found})
        raise AssertionError(f"{class_name} missing methods: " + ", ".join(missing))
    probe = ast.ClassDef(name="Probe", bases=[], keywords=[], body=found, decorator_list=[])
    ns = literals(tree)
    ns.update({"math": math, "random": random, "deque": deque})
    if extra:
        ns.update(extra)
    compile_nodes(tree, [probe], ns)
    return ns["Probe"], ns


def run_blockablock(src, rng):
    tree = ast.parse(src)
    names = {"TETROS", "PENTAS", "HEXAS"}
    families = {k: v for k, v in literals(tree).items() if k in names}
    ns = functions(src, {"shape_bounds", "shape_dimensions", "spawn_position", "_is_square_tetromino", "_is_line_tetromino", "rotate"},
                   {"COLS": 10, "ROWS": 20, "cols": 10})
    shapes = [shape for family in families.values() for shape in family]
    assert len(shapes) >= 20
    checks = 0
    for _ in range(5000):
        shape = rng.choice(shapes)
        colour = (235, 62, 76)
        cells = [(x, y, colour) for x, y in shape]
        if len(set((x, y) for x, y, _ in cells)) != len(cells):
            raise AssertionError("BlockaBlock source shape contains duplicates")
        spun = cells
        for _turn in range(4):
            spun = ns["rotate"](spun)
        bounds = ns["shape_bounds"](cells)
        bx, by = bounds[0], bounds[2]
        expected = sorted(cells) if len(cells) == 4 else sorted((x - bx, y - by, c) for x, y, c in cells)
        if sorted(spun) != expected:
            raise AssertionError("BlockaBlock four-turn rotation drifted")
        width, height = ns["shape_dimensions"](cells)
        sx, sy = ns["spawn_position"](cells)
        if width < 1 or height < 1 or sx < 0 or sx + width > 10 or sy > 0:
            raise AssertionError("BlockaBlock generated an invalid spawn pose")
        checks += 1

    # Save recovery: the loader must reject malformed dimensions before a
    # truncated board can reach the live collision and line-clear routines.
    color_names = ("TEAL", "BLUE", "RED", "PURPLE", "ORANGE", "YELLOW", "GREEN",
                   "PINK", "CYAN", "MAROON", "GREY", "AQUA", "PEACH", "LIME")
    constants = literals(tree)
    palette = [constants[name] for name in color_names]
    black = constants["BLACK"]
    sample = [(x, y, palette[0]) for x, y in families["TETROS"][0]]
    def make_saved_state(board):
        return {
            "cols": 10, "rows": 10, "grid": board,
            "shape": sample, "shape_size": 4,
            "next_shape": sample, "next_size": 4,
            "hold_shape": None, "hold_size": None,
            "sx": 3, "sy": -1, "score": 0, "level": 1,
            "lines_cleared": 0, "speed": 0.6, "colors_available": 4,
            "special_mode": False, "special_goal": 0,
        }
    loader = functions(src, {"shape_bounds", "load_game_state"}, {
        "_save_data": {"game_state": make_saved_state([[black] * 10 for _ in range(10)])},
        "BLACK": black, "ALL_COLORS": palette,
        "START_COLS": 10, "START_ROWS": 10, "MAX_COLS": constants["MAX_COLS"],
        "MAX_ROWS": constants["MAX_ROWS"], "cols": 10, "rows": 10,
        "grid": [[black] * 10 for _ in range(10)], "has_game_save": True,
    })
    if not loader["load_game_state"]() or len(loader["grid"]) != 10:
        raise AssertionError("BlockaBlock rejected a valid saved board")
    checks += 1
    loader["_save_data"] = {"game_state": make_saved_state([[black] * 10 for _ in range(9)])}
    if loader["load_game_state"]() or loader["has_game_save"]:
        raise AssertionError("BlockaBlock accepted a truncated saved board")
    checks += 1
    loader["_save_data"] = {"game_state": make_saved_state([[black] * 9 for _ in range(10)])}
    if loader["load_game_state"]():
        raise AssertionError("BlockaBlock accepted a saved row with the wrong width")
    checks += 1
    loader["_save_data"] = []
    if loader["load_game_state"]():
        raise AssertionError("BlockaBlock accepted a non-dictionary save envelope")
    checks += 1

    malformed_cases = []
    bad = make_saved_state([[black] * 10 for _ in range(10)])
    bad["grid"] = [[black] * 10 for _ in range(10)]
    bad["grid"][4][4] = object()
    malformed_cases.append(("invalid board cell", bad))
    bad = make_saved_state([[black] * 10 for _ in range(10)])
    bad["shape"] = [(0, 0, palette[0])] * 4
    malformed_cases.append(("duplicate shape cells", bad))
    bad = make_saved_state([[black] * 10 for _ in range(10)])
    bad["speed"] = float("nan")
    malformed_cases.append(("non-finite speed", bad))
    bad = make_saved_state([[black] * 10 for _ in range(10)])
    bad["score"] = "999999"
    malformed_cases.append(("non-numeric score", bad))
    bad = make_saved_state([[black] * 10 for _ in range(10)])
    bad["cols"] = 100000
    malformed_cases.append(("oversized board", bad))
    for label, bad_state in malformed_cases:
        loader["_save_data"] = {"game_state": bad_state}
        if loader["load_game_state"]():
            raise AssertionError(f"BlockaBlock accepted {label}")
        checks += 1
    return checks


def run_cublock(src, rng):
    tree = ast.parse(src)
    constants = literals(tree)
    cols, rows = constants["GRID_COLS"], constants["GRID_ROWS"]
    ns = functions(src, {"apply_gravity", "find_matches"}, {"GRID_COLS": cols, "GRID_ROWS": rows})
    checks = 0
    for _ in range(1800):
        grid = [[rng.choice((None, None, 1, 2, 3, 4)) for _ in range(cols)] for _ in range(rows)]
        before = [[grid[y][x] for y in range(rows) if grid[y][x] is not None] for x in range(cols)]
        ns["apply_gravity"](grid)
        for x in range(cols):
            values = [grid[y][x] for y in range(rows) if grid[y][x] is not None]
            if values != before[x]:
                raise AssertionError("CuBlock gravity changed a column's piece order")
            first = next((y for y in range(rows) if grid[y][x] is not None), rows)
            if any(grid[y][x] is not None for y in range(first) ):
                raise AssertionError("CuBlock gravity left a floating gap")
        for x, y in ns["find_matches"](grid):
            colour = grid[y][x]
            if not colour or any(grid[y + dy][x + dx] != colour for dx in (0, 1) for dy in (0, 1)):
                raise AssertionError("CuBlock reported a false 2x2 match")
        checks += 1
    Block, block_ns = class_methods(src, "Block", {"valid", "rotate"},
                                    {"GRID_COLS": cols, "GRID_ROWS": rows, "random": rng})
    for _ in range(900):
        grid = [[None if rng.random() < 0.8 else rng.randrange(1, 6) for _ in range(cols)] for _ in range(rows)]
        block = object.__new__(Block)
        block.special = rng.choice((None, "line_block", "drill_block", "double_drill_block", "stripe_bomb"))
        block.orientation = rng.choice(("horizontal", "vertical"))
        block.colors = [rng.randrange(1, 6) for _ in range(4)]
        block.x, block.y, block.grid = rng.randrange(cols), rng.randrange(rows), grid
        original = (block.orientation, block.x, block.colors[:])
        block.rotate()
        if block.special in (None, "line_block") and not block.valid(block.x, block.y):
            if (block.orientation, block.x, block.colors) != original:
                raise AssertionError("CuBlock kept an invalid rotation")
        checks += 1
    return checks


def run_fluxablock(src, rng):
    Piece, ns = class_methods(src, "Piece", {"__init__", "get_absolute_cells", "rotate"}, {"COLS": 12})
    checks = 0
    for _ in range(1800):
        w, h = rng.randint(1, 5), rng.randint(1, 5)
        cells = [(x, y, rng.choice(("POS", "NEG")), bool(rng.getrandbits(1)))
                 for y in range(h) for x in range(w) if rng.random() < 0.55]
        if not cells:
            cells = [(0, 0, "POS", False)]
        piece = Piece(cells)
        min_x = min(c[0] for c in piece.cells)
        min_y = min(c[1] for c in piece.cells)
        original = sorted((x - min_x, y - min_y, pol, edge) for x, y, pol, edge in piece.cells)
        for _turn in range(4):
            piece.rotate()
        if sorted(piece.cells) != original:
            raise AssertionError("FluxABlock rotation changed piece occupancy")
        checks += 1

    Game, game_ns = class_methods(src, "FluxABlock", {"find_clears"},
                                  {"COLS": 12, "ROWS": 20})
    for _ in range(1200):
        game = object.__new__(Game)
        game.grid = [[None if rng.random() < 0.62 else (rng.choice(("POS", "NEG", "PUR", "YEL")), 0)
                      for _ in range(12)] for _ in range(20)]
        game.longest_chain = 0
        for chain, multiplier, kind in game.find_clears():
            if not chain or any(not (0 <= r < 20 and 0 <= c < 12) for r, c in chain):
                raise AssertionError("FluxABlock generated an invalid clear group")
            if multiplier < 1 or kind not in {"LINE_H", "LINE_V", "ARROW_CLASH"}:
                raise AssertionError("FluxABlock generated an invalid clear descriptor")
        checks += 1
    return checks


def run_fuseablock(src, rng):
    ns = functions(src, {"normalize_blocks", "rotate_blocks"})
    checks = 0
    for _ in range(5000):
        points = set()
        while len(points) < rng.randint(1, 12):
            points.add((rng.randrange(8), rng.randrange(8)))
        blocks = sorted(points)
        normalized = ns["normalize_blocks"](blocks)
        if len(normalized) != len(set(normalized)) or min(x for x, _ in normalized) != 0 or min(y for _, y in normalized) != 0:
            raise AssertionError("FuseABlock normalization is not unique and origin-based")
        spun = blocks
        for _turn in range(4):
            spun = ns["rotate_blocks"](spun)
        expected = ns["normalize_blocks"](blocks)
        if sorted(spun) != sorted(expected):
            raise AssertionError("FuseABlock four-way block rotation drifted")
        checks += 1
    return checks


def run_lockablock(src, rng):
    tree = ast.parse(src)
    constants = literals(tree)
    cols, rows = constants["COLS"], constants["ROWS"]
    ns = functions(src, {"rotate", "valid", "can_move_down", "register_movement"},
                   {"COLS": cols, "ROWS": rows, "MAX_LOCK_RESETS": 8})
    checks = 0
    for _ in range(3000):
        shape = {(rng.randrange(4), rng.randrange(4)) for _ in range(rng.randint(1, 8))}
        shape = list(shape)
        spun = shape
        for _turn in range(4):
            spun = ns["rotate"](spun, 4)
        if sorted(spun) != sorted(shape):
            raise AssertionError("LockABlock rotation changed piece geometry")
        ns["grid"] = [[None for _ in range(cols)] for _ in range(rows)]
        for _ in range(5):
            sx, sy, flip = rng.randrange(cols // 2), rng.randrange(-3, rows), rng.randrange(2)
            if ns["valid"](shape, sx, sy, flip):
                can_fall = ns["can_move_down"](shape, sx, sy, flip)
                if can_fall:
                    for x, y in shape:
                        if sy + y + 1 >= rows:
                            raise AssertionError("LockABlock allowed a piece to fall through the floor")
        checks += 1
    # The lock-delay reset counter must remain bounded under repeated inputs.
    ns.update({"sy": 18, "lowest_sy": 18, "lock_resets": 0, "lock_timer": 0.3,
               "cur_shape": [(0, 0)], "sx": 0, "flip": 0,
               "can_move_down": lambda *_args: False})
    for _ in range(5000):
        ns["register_movement"]()
    if ns["lock_resets"] > 8:
        raise AssertionError("LockABlock lock delay reset escaped its cap")
    checks += 5000

    # Save recovery: reject malformed dimensions and payload types without
    # installing partial state. Also preserve a legitimate in-progress save.
    shape, size = literals(tree)["SHAPES"][0]
    valid_save = {
        "has_saved_game": True,
        "grid": [[None for _ in range(cols)] for _ in range(rows)],
        "score": 120, "level": 2, "clears": 3,
        "cur_shape": shape, "cur_size": size,
        "nxt_shape": shape, "nxt_size": size,
        "hld_shape": None, "hld_size": 0, "hld_used": False,
        "sx": 3, "sy": 4, "flip": 0, "fall": 0.1,
        "lock_timer": 0.0, "lock_resets": 0, "lowest_sy": 4,
        "level_up_active": False, "level_up_color": 0,
    }
    loader = functions(src, {"load_saved_game"}, {
        "save_data": valid_save, "ROWS": rows, "COLS": cols,
        "MAX_LOCK_RESETS": constants["MAX_LOCK_RESETS"],
        "grid": [[None for _ in range(cols)] for _ in range(rows)],
        "has_saved_game": True,
    })
    if not loader["load_saved_game"]() or len(loader["grid"]) != rows:
        raise AssertionError("LockABlock rejected a valid saved game")
    checks += 1
    bad_save = dict(valid_save)
    bad_save["grid"] = bad_save["grid"][:-1]
    loader["save_data"] = bad_save
    if loader["load_saved_game"]() or loader["has_saved_game"]:
        raise AssertionError("LockABlock accepted a truncated saved board")
    checks += 1
    bad_save = dict(valid_save)
    bad_save["grid"] = [row[:-1] for row in bad_save["grid"]]
    loader["save_data"] = bad_save
    if loader["load_saved_game"]():
        raise AssertionError("LockABlock accepted a saved row with the wrong width")
    checks += 1
    loader["save_data"] = []
    loader["has_saved_game"] = True
    if loader["load_saved_game"]():
        raise AssertionError("LockABlock accepted a non-dictionary save envelope")
    checks += 1

    malformed_cases = []
    bad = dict(valid_save)
    bad["grid"] = [row[:] for row in valid_save["grid"]]
    bad["grid"][0][0] = 9
    malformed_cases.append(("unsupported board cell", bad))
    bad = dict(valid_save)
    bad["cur_shape"] = [(0, 0), (0, 0), (1, 0), (1, 1)]
    malformed_cases.append(("duplicate active shape cells", bad))
    bad = dict(valid_save)
    bad["fall"] = float("nan")
    malformed_cases.append(("non-finite fall timer", bad))
    bad = dict(valid_save)
    bad["lock_resets"] = 10**9
    malformed_cases.append(("unbounded lock resets", bad))
    for label, bad_state in malformed_cases:
        loader["save_data"] = bad_state
        loader["has_saved_game"] = True
        if loader["load_saved_game"]():
            raise AssertionError(f"LockABlock accepted {label}")
        checks += 1
    return checks


def run_matchablock(src, rng):
    tree = ast.parse(src)
    constants = literals(tree)
    rows, cols = 13, 12
    Block, _ = class_methods(src, "Block", {"__init__"})
    Game, ns = class_methods(src, "MatchABlock", {"check_matches"},
                             {"ROWS": rows, "COLS": cols,
                              "BLOCK_COLORS": {i: (40 * i, 30 * i, 20 * i) for i in range(1, 7)},
                              "snd_chain": None, "random": rng})
    checks = 0
    for _ in range(850):
        grid = [[Block(rng.randrange(0, 5)) for _ in range(cols)] for _ in range(rows)]
        row = rng.randrange(rows)
        col = rng.randrange(cols - 2)
        color = rng.randrange(1, 5)
        for x in range(col, col + 3):
            grid[row][x] = Block(color)
        game = object.__new__(Game)
        game.grid = grid
        game.current_chain = 1
        game.state = "PLAYING"
        game.clears = 0
        game.level = 1
        game.score = 0
        game.high_score = 0
        game.screen_shake = 0
        game.cursor_y = rows // 2
        game.message = ""
        game.message_timer = 0
        game.spawn_particles = lambda *_args: None
        game.expand_board_for_level = lambda: None
        game.check_matches()
        matched = sum(1 for line in grid for block in line if block.state == "MATCH")
        if matched < 3 or game.score <= 0 or game.clears < 3:
            raise AssertionError("MatchABlock failed to score a guaranteed three-block match")
        checks += 1
    return checks


def run_mirrorblock(src, rng):
    tree = ast.parse(src)
    constants = literals(tree)
    rows, cols = constants["ROWS"], constants["COLS"]
    Piece, _ = class_methods(src, "Piece", {"__init__", "get_absolute_cells", "get_rotated_cells"},
                             {"SHAPES": constants["SHAPES"], "COLS": cols,
                              "BOARD_Y": 0, "CELL_SIZE": constants["CELL_SIZE"]})
    Game, _ = class_methods(src, "MirrorBlockGame", {"is_board_connected", "is_valid_pos"},
                            {"ROWS": rows, "COLS": cols})
    checks = 0
    for _ in range(1200):
        shape_id = rng.choice(list(constants["SHAPES"]))
        piece = Piece(shape_id)
        original = sorted(piece.cells)
        for _turn in range(4):
            piece.cells = piece.get_rotated_cells()
        if sorted(piece.cells) != original:
            raise AssertionError("MirrorBlock rotation changed piece geometry")

        board = [[None if rng.random() < 0.15 else 1 for _ in range(cols)] for _ in range(rows)]
        game = object.__new__(Game)
        result = game.is_board_connected(board)
        # Compare with an independent component count.
        occupied = {(r, c) for r in range(rows) for c in range(cols) if board[r][c] is not None}
        if not occupied:
            expected = True
        else:
            seen = {next(iter(occupied))}
            todo = list(seen)
            while todo:
                r, c = todo.pop()
                for p in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)):
                    if p in occupied and p not in seen:
                        seen.add(p)
                        todo.append(p)
            expected = seen == occupied
        if result != expected:
            raise AssertionError("MirrorBlock connectivity did not match the independent flood fill")
        checks += 1
    return checks


class Vec2:
    __slots__ = ("x", "y")
    def __init__(self, x=0.0, y=0.0): self.x, self.y = float(x), float(y)
    def copy(self): return Vec2(self.x, self.y)
    def update(self, x, y): self.x, self.y = float(x), float(y)
    def length_squared(self): return self.x * self.x + self.y * self.y
    def scale_to_length(self, length):
        current = math.sqrt(self.length_squared())
        if current > 0:
            ratio = length / current
            self.x *= ratio
            self.y *= ratio
    def __mul__(self, scale): return Vec2(self.x * scale, self.y * scale)
    def __imul__(self, scale): self.x *= scale; self.y *= scale; return self
    def __iadd__(self, other): self.x += other.x; self.y += other.y; return self


def run_popablock(src, rng):
    tree = ast.parse(src)
    constants = literals(tree)
    ns = functions(src, {"danger_line_timer_step"}, {
        "BOWL_TOP_Y": constants["BOWL_TOP_Y"],
        "DANGER_GRACE_SECONDS": constants["DANGER_GRACE_SECONDS"],
        "DANGER_COUNTDOWN_SECONDS": constants["DANGER_COUNTDOWN_SECONDS"],
        "DANGER_MAX_SPEED": constants["DANGER_MAX_SPEED"], "math": math,
    })
    timer_fn = ns["danger_line_timer_step"]
    checks = 0
    for _ in range(50000):
        # Simulate fresh balls crossing the line at shooter speed. They must never
        # start or retain a warning just because another shot was made.
        ball = HashableNamespace(state="ACTIVE", pos=Vec2(640, 100), r=42,
                                     velocity=Vec2(rng.uniform(-15, 15), rng.uniform(900, 1500)))
        timer, grace, ended = timer_fn([ball], 0.0, 0.0, 1 / 60)
        if timer or grace or ended:
            raise AssertionError("PopABlock fresh-shot pass-through activated the timer")
        checks += 1

    settled = HashableNamespace(state="ACTIVE", pos=Vec2(640, 222), r=42, velocity=Vec2())
    timer = grace = 0.0
    for _ in range(int(constants["DANGER_GRACE_SECONDS"] * 60)):
        timer, grace, ended = timer_fn([settled], timer, grace, 1 / 60)
        if ended:
            raise AssertionError("PopABlock ended a run during the grace period")
        checks += 1
    elapsed = 0.0
    for _ in range(int(constants["DANGER_COUNTDOWN_SECONDS"] * 60)):
        timer, grace, ended = timer_fn([settled], timer, grace, 1 / 60)
        elapsed += 1 / 60
        if ended and elapsed < constants["DANGER_COUNTDOWN_SECONDS"] - 1e-6:
            raise AssertionError("PopABlock countdown ended early")
        checks += 1
    if not ended or abs(timer - constants["DANGER_COUNTDOWN_SECONDS"]) > 1e-7:
        raise AssertionError("PopABlock full danger countdown did not complete")

    # Exercise the actual PopABlock continuous-collision solver with a lightweight
    # vector type. No SDL window, audio device or installed Pygame is required.
    Game, game_ns = class_methods(src, "PopABlockGame", {"run_physics"}, {
        "BOWL_CX": 960, "BOWL_CY": 660,
        "BOWL_R": constants["BOWL_R"], "math": math,
    })
    balls = []
    for _ in range(90):
        radius = rng.uniform(18, 38)
        angle = rng.uniform(0, math.tau)
        distance = rng.uniform(0, constants["BOWL_R"] - radius - 5)
        x = 960 + math.cos(angle) * distance
        y = 660 + math.sin(angle) * distance
        balls.append(HashableNamespace(
            pos=Vec2(x, y), old_pos=Vec2(x, y), velocity=Vec2(rng.uniform(-80, 80), rng.uniform(-80, 80)),
            r=radius, mass=radius, state="ACTIVE", sleeping=False, sleep_timer=0.0,
            has_collided=False, touching=set(),
        ))
    game = HashableNamespace(balls=balls, _physics_accumulator=0.0)
    game.run_physics = types.MethodType(Game.run_physics, game)
    for frame in range(720):
        game.run_physics(1 / 60)
        for ball in balls:
            values = (ball.pos.x, ball.pos.y, ball.velocity.x, ball.velocity.y)
            if not all(math.isfinite(value) for value in values):
                raise AssertionError("PopABlock physics produced a non-finite state")
            if ball.velocity.length_squared() > 2400.1 ** 2:
                raise AssertionError("PopABlock physics exceeded its speed cap")
        checks += 90
    return checks


def run_puzzleblock(src, rng):
    tree = ast.parse(src)
    constants = literals(tree)
    rows, cols = constants["ROWS"], constants["COLS"]
    ns = functions(src, {"_valid_saved_shape", "apply_global_gravity"},
                   {"ROWS": rows, "COLS": cols, "snd_land": None})
    checks = 0
    for _ in range(12000):
        points = [(rng.randrange(8), rng.randrange(8)) for _ in range(rng.randrange(0, 20))]
        result = ns["_valid_saved_shape"](points)
        if result is not None and (len(result) != len(points) or len(set(result)) != len(result)):
            raise AssertionError("PuzzleBlock accepted a malformed saved shape")
        checks += 1
    for _ in range(900):
        board = [[rng.randrange(0, 5) if rng.random() < 0.5 else 0 for _ in range(cols)] for _ in range(rows)]
        before = [[board[y][x] for y in range(rows) if board[y][x] > 0] for x in range(cols)]
        ns["board"] = board
        ns["apply_global_gravity"]()
        for x in range(cols):
            after = [board[y][x] for y in range(rows) if board[y][x] > 0]
            if after != list(reversed(before[x])):
                raise AssertionError("PuzzleBlock gravity changed the expected bottom-up column order")
            first = next((y for y in range(rows) if board[y][x] > 0), rows)
            if any(board[y][x] > 0 for y in range(first)):
                raise AssertionError("PuzzleBlock gravity left a floating gap")
        checks += 1
    return checks


def run_riskyblock(src, rng):
    tree = ast.parse(src)
    constants = literals(tree)
    Piece, _ = class_methods(src, "Piece", {"__init__", "get_absolute_cells", "rotate"},
                             {"SHAPES_DICT": constants["SHAPES_DICT"], "COLS": constants["COLS"]})
    Game, _ = class_methods(src, "RiskyBlock", {"generate_targets"},
                            {"ROWS": constants["ROWS"], "COLS": constants["COLS"], "random": rng})
    checks = 0
    for shape_type in constants["SHAPES_DICT"]:
        piece = Piece(shape_type)
        min_x = min(x for x, y in piece.cells)
        min_y = min(y for x, y in piece.cells)
        original = sorted(piece.cells) if shape_type == "O" else sorted((x - min_x, y - min_y) for x, y in piece.cells)
        for _ in range(4):
            piece.rotate()
        if sorted(piece.cells) != original:
            raise AssertionError("RiskyBlock rotation changed piece geometry")
        checks += 1
    for _ in range(3000):
        game = object.__new__(Game)
        game.grid = [[None if rng.random() < 0.85 else 1 for _ in range(constants["COLS"])]
                     for _ in range(constants["ROWS"])]
        level = rng.randint(1, 40)
        targets = game.generate_targets(level, bool(rng.getrandbits(1)))
        if targets != sorted(set(targets)) or any(not 0 <= row < constants["ROWS"] for row in targets):
            raise AssertionError("RiskyBlock produced invalid target rows")
        if not 1 <= len(targets) <= 5:
            raise AssertionError("RiskyBlock generated an unsupported target count")
        checks += 1
    return checks


def run_slideablock(src, rng):
    tree = ast.parse(src)
    constants = literals(tree)
    rows, cols = constants["ROWS"], constants["COLS"]
    Game, _ = class_methods(src, "SlideABlock", {"move_cursor_step"}, {"ROWS": rows, "COLS": cols})
    checks = 0
    game = object.__new__(Game)
    game.holding_block = True
    game.cursor_x, game.cursor_y = cols // 2, rows // 2
    for _ in range(20000):
        game.move_cursor_step(rng.randint(-5, 5), rng.randint(-5, 5))
        if not (0 <= game.cursor_x < cols and 0 <= game.cursor_y < rows):
            raise AssertionError("SlideABlock cursor escaped board bounds")
        checks += 1
    return checks


def run_stackablock(src, rng):
    tree = ast.parse(src)
    constants = literals(tree)
    rows, cols = constants["ROWS"], constants["COLS"]
    Piece, _ = class_methods(src, "Piece", {"__init__", "get_cells", "cycle_colors"}, {"COLS": cols})
    Game, _ = class_methods(src, "StackABlock", {"find_lines_of_3"},
                            {"ROWS": rows, "COLS": cols, "SPECIAL_COLOR_VAL": constants["SPECIAL_COLOR_VAL"]})
    checks = 0
    for _ in range(4000):
        colors = [rng.randrange(1, 8) for _ in range(3)]
        piece = Piece(colors[:])
        original = piece.colors[:]
        direction = rng.choice(("left", "right"))
        for _ in range(3):
            piece.cycle_colors(direction)
        if piece.colors != original:
            raise AssertionError("StackABlock colour cycle did not return after three turns")
        cells = piece.get_cells(orientation=rng.choice(("V", "H")), gap1=rng.randrange(3), gap2=rng.randrange(3))
        if len(cells) != 3 or len(set(cells)) != 3:
            raise AssertionError("StackABlock piece generated duplicate or missing cells")
        checks += 1
    for _ in range(500):
        game = object.__new__(Game)
        game.grid = [[rng.choice((0, 0, 0, 1, 2, 3, constants["SPECIAL_COLOR_VAL"]))
                      for _ in range(cols)] for _ in range(rows)]
        matches = game.find_lines_of_3()
        for r, c in matches:
            if not (0 <= r < rows and 0 <= c < cols):
                raise AssertionError("StackABlock returned an out-of-bounds match cell")
        checks += 1
    return checks


def run_wireblock(src, rng):
    Game, ns = class_methods(src, "Game",
                            {"grounded", "_record_grounded_action", "try_move", "try_rotate", "soft_drop", "update"},
                            {"LOCK_DELAY": 0.48, "MAX_LOCK_RESETS": 8, "CELL": 30, "FPS": 60})
    helper_nodes = ast.parse('''
def _valid(self, piece, dx=0, dy=0, rot=None):
    x, y = self.cur.x + dx, self.cur.y + dy
    return 0 <= x < 10 and 0 <= y < 20

def lock(self):
    self.over = True
    self.lock_count += 1
''').body
    tree = ast.parse(src)
    src_class = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "Game")
    selected = [n for n in src_class.body if isinstance(n, ast.FunctionDef)
                and n.name in {"grounded", "_record_grounded_action", "try_move", "try_rotate", "soft_drop", "update"}]
    cls_node = ast.ClassDef(name="WireProbe", bases=[], keywords=[], body=selected + helper_nodes, decorator_list=[])
    wire_ns = {"LOCK_DELAY": 0.48, "MAX_LOCK_RESETS": 8, "CELL": 30, "FPS": 60}
    compile_nodes(tree, [cls_node], wire_ns)
    Probe = wire_ns["WireProbe"]

    class Piece:
        x = 0
        y = 19
        def rotate(self, _grid): return True
        def cells(self, dx=0, dy=0, rot=None): return [(self.x + dx, self.y + dy, 0, 0)]

    probe = Probe()
    probe.cur = Piece()
    probe.grid = []
    probe.lock_timer = 0.0
    probe.lock_resets = 0
    probe.fall_px = 0.0
    probe.base_speed = 100000.0
    probe.over = False
    probe.lock_count = 0
    checks = 0
    for _ in range(12000):
        if probe.over:
            probe.over = False
            probe.lock_timer = 0.0
            probe.lock_resets = 0
            probe.cur.y = 19
        action = rng.randrange(4)
        if action == 0: probe.try_move(rng.choice((-1, 1)), 0)
        elif action == 1: probe.try_rotate()
        elif action == 2: probe.soft_drop()
        else: probe.update(rng.choice((0.001, 0.016, 0.05, 0.2)))
        if probe.lock_resets > 8 or probe.lock_timer < 0:
            raise AssertionError("WireBlock lock delay escaped its safety limits")
        checks += 1

    # The playfield must grow steadily by level and stop at its designed cap.
    wire_tree = ast.parse(src)
    configure_node = next(n for n in wire_tree.body if isinstance(n, ast.FunctionDef)
                          and n.name == "configure_play_area")
    board_ns = {"MAX_COLS": 41, "MAX_ROWS": 28, "MIN_COLS": 23,
                "MIN_ROWS": 14, "COLS": 23, "ROWS": 14, "CELL": 20,
                "PLAY_W": 460, "PLAY_H": 280, "OX": 203,
                "PANEL_OFFSET_X": 40, "SCREEN_W": 1066}
    compile_nodes(wire_tree, [configure_node], board_ns)
    sizes = []
    for level in range(1, 13):
        board_ns["configure_play_area"](level)
        sizes.append((board_ns["COLS"], board_ns["ROWS"]))
    if sizes[0] != (23, 14) or sizes[1] != (25, 16) or sizes[7] != (37, 28) or sizes[-1] != (41, 28):
        raise AssertionError(f"WireBlock board progression is incorrect: {sizes}")
    if any(b[0] < a[0] or b[1] < a[1] for a, b in zip(sizes, sizes[1:])):
        raise AssertionError("WireBlock board dimensions must never shrink between levels")
    return checks + len(sizes)


TESTS = [
    ("BlockaBlock", "blockablock.py", run_blockablock),
    ("Cublock", "cublock.py", run_cublock),
    ("FluxABlock", "fluxablock.py", run_fluxablock),
    ("FuseABlock", "fuseablock.py", run_fuseablock),
    ("LockABlock", "lockablock.py", run_lockablock),
    ("MatchABlock", "matchablock.py", run_matchablock),
    ("MirrorBlock", "mirrorblock.py", run_mirrorblock),
    ("PopABlock", "popablock.py", run_popablock),
    ("PuzzleBlock", "puzzleblock.py", run_puzzleblock),
    ("RiskyBlock", "riskyblock.py", run_riskyblock),
    ("SlideABlock", "slideablock.py", run_slideablock),
    ("StackABlock", "stackablock.py", run_stackablock),
    ("WireBlock", "wireblock.py", run_wireblock),
]


def main():
    parser = argparse.ArgumentParser(description="Stress-test every ArcadeBlock cartridge without opening a game window.")
    parser.add_argument("--seed", type=int, default=1990416)
    parser.add_argument("--skip-integrated-check", action="store_true", help="Skip the launcher integrity and MergeABlock runtime suite")
    args = parser.parse_args()
    rng = random.Random(args.seed)

    module = load_launcher()
    with module._embedded_archive() as archive:
        names = {n for n in archive.namelist() if n.endswith(".py")}
        if names != EXPECTED_GAMES:
            raise AssertionError(f"Cartridge inventory mismatch: expected {sorted(EXPECTED_GAMES)}, got {sorted(names)}")
        for filename in sorted(names):
            source = parse_source(archive, filename)
            compile(source, f"<ArcadeBlock:{filename}>", "exec")

        total = 14
        checks_by_game = {}
        for display_name, filename, test in TESTS:
            checks_by_game[display_name] = test(parse_source(archive, filename), rng)

    if not args.skip_integrated_check:
        result = module.validate_embedded_games()
        if result != 0:
            raise SystemExit(result)

    checks = sum(checks_by_game.values())
    print("\nArcadeBlock full collection stress results")
    print(f"Seed: {args.seed}")
    for name, count in checks_by_game.items():
        print(f"PASS  {name:<14} {count:>7,} targeted checks")
    print(f"PASS  {'all 14 sources':<14} {total:>7} compile checks")
    print(f"TOTAL {checks + total:>21,} targeted checks and source compiles")
    if not args.skip_integrated_check:
        print("PASS  integrated launcher checks, source matching, saves, audio, display, crash recovery, game regressions and MergeABlock physics/render stress")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"STRESS TEST FAILED: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise