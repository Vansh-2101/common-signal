"""Train a scout and rover in procedural mazes, then test their frozen code."""
import random
from collections import Counter, deque
from dataclasses import dataclass, field
from math import log2
from threading import Lock

import mesa

SYMBOLS = ("A", "B", "C", "D")
DIRECTIONS = ("North", "East", "South", "West")
DELTAS = ((0, -1), (1, 0), (0, 1), (-1, 0))
MIN_MOVES = 240
STABLE_MOVES = 24
TRAINING_LIMIT = 1200
RECOVERY_MIN_MOVES = 160
RECOVERY_LIMIT = 800
REFERENCE_TRIALS = 64
INTACT_WIRING = (0, 1, 2, 3)
SIGNAL_LEARNING_RATE = 0.22
ACCURACY_SAMPLE_INTERVAL = 10
CODE_CHECK_DIRECTIONS = (0, 1, 2, 3, 1, 0, 3, 2, 0, 1)
Cell = tuple[int, int]


class Learner(mesa.Agent):
    """Each agent stores and updates its own policy."""

    def __init__(self, model):
        super().__init__(model)
        self.table = [[self.random.uniform(-0.001, 0.001) for _ in SYMBOLS] for _ in SYMBOLS]

    def preferred(self, observation: int) -> int:
        return max(range(4), key=self.table[observation].__getitem__)

    def choose(self, observation: int, exploration: float) -> tuple[int, bool]:
        if exploration and self.random.random() < exploration:
            return self.random.randrange(4), True
        return self.preferred(observation), False

    def observe(self, observation: int, choice: int, reward: float) -> dict:
        row = self.table[observation]
        before = row[choice]
        row[choice] += SIGNAL_LEARNING_RATE * (reward - before)
        return {"before": before, "after": row[choice]}

    def learned(self, observation: int) -> int | None:
        choice = self.preferred(observation)
        return choice if self.table[observation][choice] > 0.001 else None


class Navigator:
    """Learns values for local observations. Each direction uses the same learned weights."""

    def __init__(self, rng: random.Random):
        self.weights = [rng.uniform(-0.001, 0.001) for _ in range(6)]
        self.rng = rng

    def value(self, features: tuple[float, ...]) -> float:
        return sum(weight * value for weight, value in zip(self.weights, features, strict=True))

    def choose(self, options: list[tuple[float, ...]], exploration: float) -> int:
        if exploration and self.rng.random() < exploration:
            return self.rng.randrange(4)
        return max(range(4), key=lambda action: self.value(options[action]))

    def learn(self, features: tuple[float, ...], reward: float, following: list[tuple[float, ...]]) -> None:
        future = max((self.value(option) for option in following), default=0)
        error = reward + 0.30 * future - self.value(features)
        for index, value in enumerate(features):
            self.weights[index] += 0.07 * error * value


class Practice(mesa.Model):
    def __init__(self, seed: int):
        super().__init__(rng=seed)
        self.scout, self.rover = Learner(self), Learner(self)
        self.navigation = Navigator(self.random)
        self.moves = 0
        self.streak = 0
        self.completed_mazes = 0
        self.solved_mazes = 0
        self.finished = False
        self.recent_matches: deque[bool] = deque(maxlen=20)
        self.accuracy_samples: list[dict] = []

    @property
    def agreed(self) -> int:
        return self.agreement(INTACT_WIRING)

    @property
    def done(self) -> bool:
        return self.moves >= TRAINING_LIMIT or self.finished

    def agreement(self, wiring: tuple[int, ...]) -> int:
        symbols = [self.scout.learned(direction) for direction in range(4)]
        return sum(symbol is not None and self.rover.learned(wiring[symbol]) == direction
                   for direction, symbol in enumerate(symbols))

    def learn_protocol(self, desired: int, sent: int, received: int, move: int, outcome: float,
                       wiring: tuple[int, ...]) -> dict:
        matched = desired == move
        match_feedback = 1.0 if matched else -0.55
        maze_adjustment = 0.10 * max(-1.0, min(1.0, outcome))
        feedback = match_feedback + maze_adjustment
        scout = self.scout.observe(desired, sent, feedback)
        rover = self.rover.observe(received, move, feedback)
        self.recent_matches.append(matched)
        self.moves += 1
        if self.moves == 1 or self.moves % ACCURACY_SAMPLE_INTERVAL == 0:
            self.accuracy_samples.append(self.accuracy_sample())
        self.streak = self.streak + 1 if self.agreement(wiring) == 4 else 0
        return {
            "target": feedback, "match_feedback": match_feedback, "maze_adjustment": maze_adjustment,
            "rate": SIGNAL_LEARNING_RATE, "scout": scout, "rover": rover,
        }

    def accuracy_sample(self) -> dict:
        return {"turn": self.moves, "matched": sum(self.recent_matches), "total": len(self.recent_matches)}

    def check_code(self, wiring: tuple[int, ...]) -> list[dict]:
        """Probe the same intended directions without making moves or updating policies."""
        results = []
        for desired in CODE_CHECK_DIRECTIONS:
            sent = self.scout.preferred(desired)
            received = wiring[sent]
            move = self.rover.preferred(received)
            results.append({
                "desired": DIRECTIONS[desired], "sent": SYMBOLS[sent], "received": SYMBOLS[received],
                "move": DIRECTIONS[move], "matched": move == desired,
            })
        return results

    def code_summary(self) -> dict:
        scout = [self.scout.learned(index) for index in range(4)]
        rover = [self.rover.learned(index) for index in range(4)]
        accuracy = self.accuracy_samples.copy()
        if accuracy and accuracy[-1]["turn"] != self.moves:
            accuracy.append(self.accuracy_sample())
        return {
            "scout_code": dict(zip(DIRECTIONS, (SYMBOLS[s] if s is not None else None for s in scout), strict=True)),
            "rover_code": dict(zip(SYMBOLS, (DIRECTIONS[d] if d is not None else None for d in rover), strict=True)),
            "accuracy": accuracy,
            "scores": {
                "scout": [row.copy() for row in self.scout.table],
                "rover": [row.copy() for row in self.rover.table],
                "recent_matches": sum(self.recent_matches), "recent_turns": len(self.recent_matches),
            },
        }

    def summary(self) -> dict:
        return {
            "moves": self.moves, "agreed": self.agreed, "done": self.done,
            "completed_mazes": self.completed_mazes, "solved_mazes": self.solved_mazes,
        }


def moved(board: tuple[str, ...], cell: Cell, direction: int) -> Cell:
    x, y = cell
    dx, dy = DELTAS[direction]
    nx, ny = x + dx, y + dy
    if 0 <= ny < len(board) and 0 <= nx < len(board[ny]) and board[ny][nx] != "#":
        return nx, ny
    return cell


def distances(board: tuple[str, ...], start: Cell) -> dict[Cell, int]:
    """Used only when generating a solvable maze and setting its move budget."""
    found = {start: 0}
    pending = deque([start])
    while pending:
        cell = pending.popleft()
        for direction in range(4):
            next_cell = moved(board, cell, direction)
            if next_cell not in found:
                found[next_cell] = found[cell] + 1
                pending.append(next_cell)
    return found


def proximity(pos: Cell, goal: Cell) -> int:
    return abs(pos[0] - goal[0]) + abs(pos[1] - goal[1])


@dataclass
class Maze:
    number: int
    board: tuple[str, ...]
    start: Cell
    goal: Cell
    position: Cell
    limit: int
    shortest: int
    trace: list[dict] = field(default_factory=list)
    visits: Counter[Cell] = field(default_factory=Counter)
    exits_used: Counter[tuple[Cell, int]] = field(default_factory=Counter)

    def __post_init__(self) -> None:
        self.visits[self.start] = 1

    @property
    def status(self) -> str:
        if self.position == self.goal:
            return "reached"
        return "finished" if len(self.trace) >= self.limit else "active"

    def fresh_copy(self) -> "Maze":
        return Maze(self.number, self.board, self.start, self.goal, self.start, self.limit, self.shortest)

    def move(self, practice: Practice, *, learning: bool = False,
             receiver_wiring: tuple[int, ...] = INTACT_WIRING, learn_navigation: bool = True) -> None:
        if self.status != "active":
            raise ValueError("This maze is finished. Generate a new one.")
        options = self.observations()
        exploration = max(0.06, 0.60 - 0.54 * practice.moves / 440) if learning else 0
        navigation_learning = learning and learn_navigation
        direction = practice.navigation.choose(options, exploration if navigation_learning else 0)
        recovery = False
        if not navigation_learning and self.exits_used[self.position, direction]:
            # Re-rank used exits locally without changing the learned policy or looking ahead.
            available = [index for index in range(4) if not options[index][1]]
            if len(available) > 1:
                alternative = max(available, key=lambda index: (
                    practice.navigation.value(options[index]) - 0.7 * log2(1 + self.exits_used[self.position, index])
                ))
                recovery = alternative != direction
                direction = alternative
        sent, scout_explored = practice.scout.choose(direction, exploration)
        received = receiver_wiring[sent]
        action, rover_explored = practice.rover.choose(received, exploration)
        position = moved(self.board, self.position, action)
        visits = self.visits[position]
        progress = proximity(self.position, self.goal) - proximity(position, self.goal)
        if position == self.goal:
            feedback, reward = "reached", 3.0
        elif position == self.position:
            feedback, reward = "blocked", -1.25
        else:
            feedback = "new_tile" if visits == 0 else "revisited"
            reward = (0.32 if visits == 0 else -0.22 * min(5, visits)) + 0.20 * progress - 0.04
        self.trace.append({
            "turn": len(self.trace) + 1, "sent": SYMBOLS[sent], "received": SYMBOLS[received],
            "move": DIRECTIONS[action],
            "desired": DIRECTIONS[direction], "from": self.position, "to": position,
            "feedback": feedback, "reward": round(reward, 2), "matched": direction == action,
            "recovery": recovery,
        })
        if feedback != "blocked":
            self.exits_used[self.position, action] += 1
        self.position = position
        if feedback != "blocked":
            self.visits[position] += 1
        if learning:
            update = practice.learn_protocol(direction, sent, received, action, reward, receiver_wiring)
            self.trace[-1]["score_update"] = {**update, "scout_explored": scout_explored, "rover_explored": rover_explored}
        if navigation_learning:
            following = self.observations() if self.status == "active" else []
            practice.navigation.learn(options[action], reward, following)

    def observations(self) -> list[tuple[float, ...]]:
        """Describe adjacent tiles, past visits, and the visible target's relative position."""
        options = []
        for direction in range(4):
            neighbor = moved(self.board, self.position, direction)
            visits = self.visits[neighbor]
            options.append((
                1.0, float(neighbor == self.position), float(visits == 0), min(visits, 5) / 5,
                float(proximity(self.position, self.goal) - proximity(neighbor, self.goal)),
                float(neighbor == self.goal),
            ))
        return options

    def summary(self) -> dict:
        return {
            "number": self.number, "board": self.board, "start": self.start, "goal": self.goal,
            "position": self.position, "limit": self.limit, "shortest": self.shortest,
            "trace": self.trace.copy(), "status": self.status,
        }


def generate_maze(rng: random.Random, number: int, seen: set[tuple[str, ...]]) -> Maze:
    width, height = 9, 7
    while True:
        grid = [["#"] * width for _ in range(height)]
        origin = (rng.randrange(1, width, 2), rng.randrange(1, height, 2))
        grid[origin[1]][origin[0]] = "."
        stack = [origin]
        while stack:
            x, y = stack[-1]
            neighbors = [(x + 2 * dx, y + 2 * dy) for dx, dy in DELTAS
                         if 0 < x + 2 * dx < width - 1 and 0 < y + 2 * dy < height - 1
                         and grid[y + 2 * dy][x + 2 * dx] == "#"]
            if not neighbors:
                stack.pop()
                continue
            nx, ny = rng.choice(neighbors)
            grid[(y + ny) // 2][(x + nx) // 2] = grid[ny][nx] = "."
            stack.append((nx, ny))

        # Opening a few walls gives the rover alternate routes without disconnecting cells.
        loops = [(x, y) for y in range(1, height - 1) for x in range(1, width - 1)
                 if (x + y) % 2 == 1 and grid[y][x] == "#"]
        for x, y in rng.sample(loops, k=min(3, len(loops))):
            grid[y][x] = "."

        board = tuple("".join(row) for row in grid)
        if board in seen:
            continue
        starts = [(x, y) for y, row in enumerate(board) for x, tile in enumerate(row) if tile == "."]
        rng.shuffle(starts)
        for start in starts:
            reachable = distances(board, start)
            goals = [cell for cell, steps in reachable.items() if 5 <= steps <= 10]
            if goals:
                goal = rng.choice(goals)
                seen.add(board)
                shortest = reachable[goal]
                return Maze(number, board, start, goal, start, shortest * 2 + 6, shortest)


def random_rover(maze: Maze, seed: int) -> dict:
    """Measure a rover that picks one of the same four moves uniformly."""
    rng = random.Random(f"{seed}:random-rover:{maze.number}")
    reached = 0
    for _ in range(REFERENCE_TRIALS):
        position = maze.start
        for _ in range(maze.limit):
            position = moved(maze.board, position, rng.randrange(4))
            if position == maze.goal:
                reached += 1
                break
    return {"reached": reached, "trials": REFERENCE_TRIALS}


class Recovery:
    """Relearn the code in a copy of the trained pair after a fixed channel change."""

    def __init__(self, original: Practice, wiring: tuple[int, ...], seed: int,
                 scramble_number: int, seen: set[tuple[str, ...]]):
        prefix = f"{seed}:recovery:{scramble_number}"
        self.policy = Practice(random.Random(prefix).getrandbits(32))
        self.policy.scout.table = [row.copy() for row in original.scout.table]
        self.policy.rover.table = [row.copy() for row in original.rover.table]
        self.policy.navigation.weights = original.navigation.weights.copy()
        self.wiring = wiring
        self.seen = seen
        self.training_random = random.Random(f"{prefix}:training")
        self.test_random = random.Random(f"{prefix}:test")
        self.training = generate_maze(self.training_random, 1, self.seen)
        self.before: Maze | None = None
        self.after: Maze | None = None

    @property
    def done(self) -> bool:
        return self.policy.moves >= RECOVERY_LIMIT or (
            self.policy.moves >= RECOVERY_MIN_MOVES and self.policy.streak >= STABLE_MOVES
        )

    def train(self, count: int) -> None:
        if self.done:
            raise ValueError("Recovery practice is complete. Test on a fresh maze.")
        if self.training.status != "active":
            self.training = generate_maze(self.training_random, self.training.number + 1, self.seen)
            return
        for _ in range(count):
            self.training.move(self.policy, learning=True, receiver_wiring=self.wiring, learn_navigation=False)
            if self.training.status != "active" or self.done:
                break

    def new_test(self) -> None:
        if not self.done:
            raise ValueError("Finish recovery practice before testing.")
        number = self.before.number + 1 if self.before else 1
        self.before = generate_maze(self.test_random, number, self.seen)
        self.after = self.before.fresh_copy()

    def move_test(self, original: Practice) -> None:
        if self.before is None or self.after is None:
            raise ValueError("Start a fresh recovery test first.")
        if self.before.status != "active" and self.after.status != "active":
            raise ValueError("This comparison is finished. Generate a fresh maze.")
        if self.before.status == "active":
            self.before.move(original, receiver_wiring=self.wiring)
        if self.after.status == "active":
            self.after.move(self.policy, receiver_wiring=self.wiring)

    def summary(self) -> dict:
        return {
            "moves": self.policy.moves, "done": self.done,
            "agreed": self.policy.agreement(self.wiring),
            "training": self.training.summary(),
            "before": self.before.summary() if self.before else None,
            "after": self.after.summary() if self.after else None,
            **self.policy.code_summary(),
        }


class Session:
    def __init__(self, seed: int):
        self.seed = seed
        self.practice = Practice(seed)
        self.initial = Practice(seed)
        self.maze: Maze | None = None
        self.untrained_maze: Maze | None = None
        self.scrambled_maze: Maze | None = None
        self.receiver_wiring: tuple[int, ...] | None = None
        self.recovery: Recovery | None = None
        self.seen: set[tuple[str, ...]] = set()
        self.training_random = random.Random(f"{seed}:training")
        self.test_random = random.Random(f"{seed}:test")
        self.lock = Lock()
        self.training_maze = generate_maze(self.training_random, 1, self.seen)
        self.test_count = 0
        self.reference: dict | None = None
        self.batch: dict | None = None

    def train(self, count: int) -> None:
        if self.maze is not None:
            raise ValueError("Return to training before making more learning moves.")
        if self.practice.done:
            raise ValueError("Training is finished. Start a new session to train again.")
        if self.training_maze.status != "active":
            self.training_maze = generate_maze(
                self.training_random, self.training_maze.number + 1, self.seen
            )
            return
        for _ in range(count):
            self.training_maze.move(self.practice, learning=True)
            if self.training_maze.status != "active":
                self.practice.completed_mazes += 1
                self.practice.solved_mazes += self.training_maze.status == "reached"
                self.practice.finished = (
                    self.practice.moves >= MIN_MOVES and self.practice.streak >= STABLE_MOVES
                    and self.practice.solved_mazes >= 3 and self.training_maze.status == "reached"
                )
                break
            if self.practice.done:
                break

    def new_maze(self) -> None:
        if not self.practice.done and self.practice.completed_mazes == 0:
            raise ValueError("Finish one training maze before testing the code.")
        self.test_count += 1
        self.maze = generate_maze(self.test_random, self.test_count, self.seen)
        self.untrained_maze = self.maze.fresh_copy()
        self.scrambled_maze = None
        self.receiver_wiring = None
        self.recovery = None
        self.batch = None
        self.reference = None

    def return_to_training(self) -> None:
        if self.maze is None or self.practice.done:
            raise ValueError("There is no unfinished training run to return to.")
        self.maze = None
        self.untrained_maze = None
        self.scrambled_maze = None
        self.receiver_wiring = None
        self.recovery = None
        self.batch = None
        self.reference = None

    def wiring(self, maze: Maze) -> tuple[int, ...]:
        rng = random.Random(f"{self.seed}:scramble:{maze.number}")
        order = rng.sample(range(len(SYMBOLS)), k=len(SYMBOLS))
        wiring = [0] * len(order)
        for source, destination in zip(order, order[1:] + order[:1], strict=True):
            wiring[source] = destination
        return tuple(wiring)

    def scramble(self) -> None:
        if self.maze is None or self.untrained_maze is None or (
            self.maze.status == "active" or self.untrained_maze.status == "active"
        ):
            raise ValueError("Finish the side-by-side test before scrambling signals.")
        self.scrambled_maze = self.maze.fresh_copy()
        self.receiver_wiring = self.wiring(self.maze)
        self.recovery = None

    def begin_recovery(self) -> None:
        if self.receiver_wiring is None or self.scrambled_maze is None or self.scrambled_maze.status == "active":
            raise ValueError("Finish the scrambled run before relearning.")
        if self.recovery is not None:
            raise ValueError("The recovery run has already started.")
        self.recovery = Recovery(self.practice, self.receiver_wiring, self.seed, self.test_count, self.seen)

    def recovery_action(self, kind: str, count: int) -> None:
        if self.recovery is None:
            raise ValueError("Start relearning first.")
        if kind == "recover_train":
            self.recovery.train(count)
        elif kind == "recover_test":
            self.recovery.new_test()
        else:
            self.recovery.move_test(self.practice)

    def move(self) -> None:
        if self.maze is None or self.untrained_maze is None:
            raise ValueError("Finish training before moving in a maze.")
        if self.scrambled_maze is not None and self.receiver_wiring is not None:
            self.scrambled_maze.move(self.practice, receiver_wiring=self.receiver_wiring)
            return
        if self.maze.status != "active" and self.untrained_maze.status != "active":
            raise ValueError("This comparison is finished. Scramble signals or generate a new maze.")
        if self.maze.status == "active":
            self.maze.move(self.practice)
            if self.maze.status != "active":
                self.reference = random_rover(self.maze, self.seed)
        if self.untrained_maze.status == "active":
            self.untrained_maze.move(self.initial)

    def evaluate_batch(self) -> None:
        if self.scrambled_maze is None or self.scrambled_maze.status == "active":
            raise ValueError("Finish the scrambled run before measuring more mazes.")
        if self.batch is not None:
            return
        rng = random.Random(f"{self.seed}:batch:{self.test_count}")
        seen = self.seen.copy()
        total = 32
        solved = dict.fromkeys(("untrained", "trained", "scrambled"), 0)
        for number in range(1, total + 1):
            maze = generate_maze(rng, number, seen)
            wiring = self.wiring(maze)
            for name, policy in (("untrained", self.initial), ("trained", self.practice),
                                 ("scrambled", self.practice)):
                trial = maze.fresh_copy()
                while trial.status == "active":
                    if name == "scrambled":
                        trial.move(policy, receiver_wiring=wiring)
                    else:
                        trial.move(policy)
                solved[name] += trial.status == "reached"
        self.seen.update(seen)
        self.batch = {"total": total, "solved": solved}

    def summary(self) -> dict:
        return {
            "seed": self.seed, "training": self.practice.summary(), "training_maze": self.training_maze.summary(),
            "maze": self.maze.summary() if self.maze else None,
            "untrained_maze": self.untrained_maze.summary() if self.untrained_maze else None,
            "scrambled_maze": self.scrambled_maze.summary() if self.scrambled_maze else None,
            "receiver_wiring": dict(zip(SYMBOLS, (SYMBOLS[index] for index in self.receiver_wiring), strict=True))
            if self.receiver_wiring else None,
            "batch": self.batch,
            "code_checks": {
                "learned": self.practice.check_code(INTACT_WIRING) if self.practice.moves else None,
                "scrambled": self.practice.check_code(self.receiver_wiring) if self.receiver_wiring else None,
                "adapted": self.recovery.policy.check_code(self.recovery.wiring)
                if self.recovery and self.recovery.policy.moves else None,
            },
            "recovery": self.recovery.summary() if self.recovery else None,
            "reference": self.reference,
            **self.practice.code_summary(),
        }
