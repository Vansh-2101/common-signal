import random
from copy import deepcopy

from fastapi.testclient import TestClient

from syntheticworld.api import create_app
from syntheticworld import lab
from syntheticworld.lab import Maze, Session, distances, generate_maze, random_rover


def ready(seed=42):
    session = Session(seed)
    while not session.practice.done:
        session.train(12)
    return session


def test_training_uses_real_maze_moves():
    session = Session(42)
    assert session.practice.moves == 0
    assert session.practice.scout.table is not session.practice.rover.table
    assert session.maze is None
    wall_layout = session.training_maze.board
    goal = session.training_maze.goal
    session.train(1)
    turn = session.training_maze.trace[-1]
    assert session.practice.moves == 1
    assert session.training_maze.goal == goal and session.training_maze.board == wall_layout
    assert turn["feedback"] in {"new_tile", "revisited", "blocked", "reached"}
    trained = ready()
    assert trained.practice.agreed == 4 and trained.practice.solved_mazes >= 3
    assert trained.practice.completed_mazes > 1 and trained.maze is None
    assert trained.summary() == ready().summary()


def test_generation_is_unique_and_connected():
    rng, seen = random.Random(12), set()
    for number in range(1, 31):
        maze = generate_maze(rng, number, seen)
        distance = distances(maze.board, maze.start)[maze.goal]
        assert distance == maze.shortest and distance in range(5, 11)
    assert len(seen) == 30


def test_fresh_maze_uses_the_learned_code_and_freezes_training(monkeypatch):
    session = ready()
    training_layouts = session.seen.copy()
    before = session.summary()["training"]
    weights = deepcopy((session.practice.scout.table, session.practice.rover.table, session.practice.navigation.weights))
    code = session.summary()["rover_code"]
    session.new_maze()
    maze = session.maze
    assert maze is not None and maze.board not in training_layouts
    with monkeypatch.context() as held_out:
        def unexpected_search(*_args):
            raise AssertionError("A live test move may not call the maze generator's distance check")

        held_out.setattr(lab, "distances", unexpected_search)
        while maze.status == "active":
            session.move()
    assert maze.status == "reached"
    assert session.summary()["training"] == before
    assert (session.practice.scout.table, session.practice.rover.table, session.practice.navigation.weights) == weights
    for turn in maze.trace:
        assert code[turn["sent"]] == turn["move"]
        assert turn["matched"] == (turn["desired"] == turn["move"])
        x, y = turn["to"]
        assert maze.board[y][x] == "."
    session.new_maze()
    assert session.maze is not None and session.maze.board != maze.board
    assert session.reference is None


def test_navigation_learns_from_moves_without_searching_the_board(monkeypatch):
    session = Session(42)
    initial = session.practice.navigation.weights.copy()

    def unexpected_search(*_args):
        raise AssertionError("Agents must not use the maze generator's route-distance check")

    monkeypatch.setattr(lab, "distances", unexpected_search)
    session.train(3)
    assert session.practice.navigation.weights != initial
    assert len(session.training_maze.trace) == 3


def test_frozen_scout_can_leave_the_reported_north_south_loop():
    session = ready(4271340011)
    for _ in range(4):
        session.new_maze()
    maze = session.maze
    assert maze is not None
    assert maze.start == (1, 5) and maze.goal == (7, 1)
    before = deepcopy((session.practice.scout.table, session.practice.rover.table, session.practice.navigation.weights))
    while maze.status == "active":
        session.move()
    assert maze.status == "reached" and len(maze.trace) == 18
    assert maze.trace[4]["move"] == "South"
    assert maze.trace[5]["recovery"] and maze.trace[5]["move"] == "South"
    assert (session.practice.scout.table, session.practice.rover.table, session.practice.navigation.weights) == before


def test_random_reference_uses_the_same_turn_limit_and_leaves_maze_unchanged():
    maze = Maze(1, (".....",), (0, 0), (4, 0), (0, 0), 3, 4)
    before = deepcopy(maze.summary())
    assert random_rover(maze, 42) == {"reached": 0, "trials": 64}
    assert maze.summary() == before
    maze.limit = 30
    result = random_rover(maze, 42)
    assert 0 < result["reached"] < result["trials"] == 64
    assert result == random_rover(maze, 42)


def test_held_out_generator_has_an_independent_random_stream():
    first, second = ready(), ready()
    for _ in range(50):
        second.training_random.random()
    first.new_maze()
    second.new_maze()
    assert first.maze == second.maze
    assert first.maze is not None
    assert len(first.maze.board) == len(first.training_maze.board)


def test_api_keeps_sessions_separate():
    with TestClient(create_app()) as client:
        first = client.post("/api/lab").json()
        second = client.post("/api/lab").json()
        assert first["id"] != second["id"]
        assert first["maze"] is None and first["training_maze"]["trace"] == []
        assert client.post("/api/lab/" + first["id"], json={"kind": "new_maze"}).status_code == 409
        steps = client.post("/api/lab/" + first["id"], json={"kind": "train", "count": 3}).json()
        assert steps["training"]["moves"] == 3
        separate = client.post("/api/lab/" + second["id"], json={"kind": "train"}).json()
        assert separate["training"]["moves"] == 1
        assert client.post("/api/lab/" + second["id"], json={"kind": "train", "count": 13}).status_code == 422


def test_seeded_run_matches_at_different_playback_speeds():
    with TestClient(create_app()) as client:
        a, b = (client.post("/api/lab", json={"seed": 42}).json() for _ in range(2))
        assert a["training_maze"] == b["training_maze"]
        for _ in range(3):
            a = client.post("/api/lab/" + a["id"], json={"kind": "train"}).json()
        b = client.post("/api/lab/" + b["id"], json={"kind": "train", "count": 3}).json()
        assert a["id"] != b["id"]
        assert {key: value for key, value in a.items() if key != "id"} == {
            key: value for key, value in b.items() if key != "id"
        }


def test_early_test_can_return_to_the_same_unfinished_training_run():
    with TestClient(create_app()) as client:
        start = client.post("/api/lab", json={"seed": 8}).json()
        url = "/api/lab/" + start["id"]
        paused = start
        while paused["training"]["completed_mazes"] == 0:
            paused = client.post(url, json={"kind": "train", "count": 12}).json()
        tested = client.post(url, json={"kind": "new_maze"}).json()
        assert tested["maze"]["board"] != paused["training_maze"]["board"]
        assert client.post(url, json={"kind": "train"}).status_code == 409
        step = client.post(url, json={"kind": "move"}).json()
        assert step["training"] == paused["training"]
        restored = client.post(url, json={"kind": "return_to_training"}).json()
        assert restored == paused
        next_maze = client.post(url, json={"kind": "train"}).json()
        assert next_maze["training_maze"]["number"] == paused["training_maze"]["number"] + 1
        trained = client.post(url, json={"kind": "train"}).json()
        assert trained["training"]["moves"] == paused["training"]["moves"] + 1


def test_comparison_and_scramble_share_maze_without_changing_any_policy():
    session = ready()
    initial = Session(42).practice

    def weights(policy):
        return policy.scout.table, policy.rover.table, policy.navigation.weights

    assert weights(session.initial) == weights(initial)
    trained_weights = deepcopy(weights(session.practice))
    session.new_maze()
    assert session.maze is not None and session.untrained_maze is not None
    expected = session.maze.fresh_copy()
    assert session.untrained_maze == expected
    while any(trial.status == "active" for trial in (session.maze, session.untrained_maze)):
        session.move()
    while expected.status == "active":
        expected.move(initial)
    assert session.untrained_maze == expected
    intact_trace = deepcopy(session.maze.trace)

    session.scramble()
    assert session.scrambled_maze == session.maze.fresh_copy()
    while session.scrambled_maze.status == "active":
        session.move()
    wiring = session.summary()["receiver_wiring"]
    assert set(wiring) == set(wiring.values()) == set(lab.SYMBOLS)
    assert all(sent != received for sent, received in wiring.items())
    code = session.summary()["rover_code"]
    assert all(turn["move"] == code[wiring[turn["sent"]]]
               and turn["received"] == wiring[turn["sent"]] for turn in session.scrambled_maze.trace)
    assert session.maze.trace == intact_trace
    seen_before = session.seen.copy()
    session.evaluate_batch()
    assert len(session.seen - seen_before) == 32
    assert session.batch["total"] == 32
    assert all(0 <= count <= 32 for count in session.batch["solved"].values())
    assert weights(session.initial) == weights(initial)
    assert weights(session.practice) == trained_weights
    assert session.maze.trace == intact_trace


def test_comparison_actions_require_completed_trial_and_batch_is_repeatable():
    with TestClient(create_app()) as client:
        initial = client.post("/api/lab", json={"seed": 42}).json()
        url = "/api/lab/" + initial["id"]

        def submit(kind, count=1):
            response = client.post(url, json={"kind": kind, "count": count})
            assert response.status_code == 200, response.text
            return response.json()

        state = initial
        while not state["training"]["done"]:
            state = submit("train", 12)
        state = submit("new_maze")
        assert client.post(url, json={"kind": "scramble"}).status_code == 409
        while any(state[key]["status"] == "active" for key in ("maze", "untrained_maze")):
            state = submit("move")
        state = submit("scramble")
        assert client.post(url, json={"kind": "evaluate_batch"}).status_code == 409
        while state["scrambled_maze"]["status"] == "active":
            state = submit("move")
        result = submit("evaluate_batch")
        assert submit("evaluate_batch") == result
        assert result["scrambled_maze"] == state["scrambled_maze"]
        next_maze = submit("new_maze")
        assert next_maze["scrambled_maze"] is None and next_maze["batch"] is None


def test_recovery_relearns_through_one_fixed_channel_and_freezes_on_unseen_maze():
    session = ready(42)
    session.new_maze()
    while session.maze.status == "active" or session.untrained_maze.status == "active":
        session.move()
    session.scramble()
    while session.scrambled_maze.status == "active":
        session.move()
    session.begin_recovery()
    recovery = session.recovery
    wiring = recovery.wiring
    navigate = session.practice.navigation.weights.copy()
    original = deepcopy((session.practice.scout.table, session.practice.rover.table))
    assert recovery.policy.agreement(wiring) == 0
    assert recovery.policy.rover.table == original[1]
    assert recovery.policy.rover.table[0] is not session.practice.rover.table[0]

    before_first = recovery.policy.code_summary()["scores"]
    recovery.train(1)
    turn = recovery.training.trace[0]
    assert turn["received"] != turn["sent"]
    check_score_changes(before_first, recovery.policy.code_summary()["scores"], turn)

    while not recovery.done:
        recovery.train(12)
        for turn in recovery.training.trace:
            assert turn["received"] == lab.SYMBOLS[wiring[lab.SYMBOLS.index(turn["sent"])]]
    assert recovery.policy.agreement(wiring) == 4
    assert (recovery.policy.scout.table, recovery.policy.rover.table) != original
    assert (session.practice.scout.table, session.practice.rover.table) == original
    assert recovery.policy.navigation.weights == session.practice.navigation.weights == navigate

    seen_before_test = session.seen.copy()
    recovery.new_test()
    assert recovery.before.board not in seen_before_test
    assert recovery.before == recovery.after
    frozen = deepcopy((recovery.policy.scout.table, recovery.policy.rover.table))
    practice_accuracy = recovery.summary()["accuracy"]
    while recovery.before.status == "active" or recovery.after.status == "active":
        recovery.move_test(session.practice)
    assert recovery.before.status == "finished"
    assert recovery.after.status == "reached"
    assert all(turn["matched"] for turn in recovery.after.trace)
    assert all("score_update" not in turn for turn in recovery.after.trace)
    assert (recovery.policy.scout.table, recovery.policy.rover.table) == frozen
    assert recovery.policy.navigation.weights == navigate
    assert recovery.wiring == session.receiver_wiring == wiring
    assert recovery.summary()["accuracy"] == practice_accuracy


def check_score_changes(before, after, turn):
    update = turn["score_update"]
    scout_cell = lab.DIRECTIONS.index(turn["desired"]), lab.SYMBOLS.index(turn["sent"])
    rover_cell = lab.SYMBOLS.index(turn["received"]), lab.DIRECTIONS.index(turn["move"])
    assert update["match_feedback"] == (1.0 if turn["matched"] else -0.55)
    assert update["target"] == update["match_feedback"] + update["maze_adjustment"]
    for agent, (row, column) in (("scout", scout_cell), ("rover", rover_cell)):
        old = before[agent][row][column]
        new = old + update["rate"] * (update["target"] - old)
        assert update[agent] == {"before": old, "after": new}
        expected = deepcopy(before[agent])
        expected[row][column] = new
        assert after[agent] == expected


def test_api_exposes_only_the_actual_updates_for_a_single_training_turn():
    with TestClient(create_app()) as client:
        start = client.post("/api/lab", json={"seed": 42}).json()
        next_state = client.post("/api/lab/" + start["id"], json={"kind": "train", "count": 1}).json()
    turn = next_state["training_maze"]["trace"][0]
    assert turn["sent"] == turn["received"]
    check_score_changes(start["scores"], next_state["scores"], turn)
    assert start["scores"]["recent_turns"] == 0
    assert next_state["scores"]["recent_turns"] == 1
    assert next_state["scores"]["recent_matches"] == int(turn["matched"])


def test_accuracy_history_uses_actual_matches_and_follows_across_practice_mazes():
    session = Session(42)
    matches = []
    while len(matches) < 67:
        previous = session.practice.moves
        session.train(1)
        if session.practice.moves > previous:
            matches.append(session.training_maze.trace[-1]["matched"])
    assert session.training_maze.number > 1
    rolling = session.summary()["accuracy"]
    assert [sample["turn"] for sample in rolling] == [1, 10, 20, 30, 40, 50, 60, 67]
    for sample in rolling:
        end = sample["turn"]
        expected = matches[max(0, end - 20):end]
        assert sample == {"turn": end, "matched": sum(expected), "total": len(expected)}


def test_code_checks_ask_the_same_ten_directions_without_training_or_moving():
    session = ready(42)
    session.new_maze()
    while session.maze.status == "active" or session.untrained_maze.status == "active":
        session.move()
    session.scramble()
    while session.scrambled_maze.status == "active":
        session.move()
    session.begin_recovery()
    while not session.recovery.done:
        session.recovery.train(12)

    original = deepcopy((session.practice.code_summary(), session.recovery.summary()))
    checks = session.summary()["code_checks"]
    assert session.summary()["code_checks"] == checks
    assert (session.practice.code_summary(), session.recovery.summary()) == original
    directions = [lab.DIRECTIONS[index] for index in lab.CODE_CHECK_DIRECTIONS]
    assert len(directions) == 10
    wiring = session.summary()["receiver_wiring"]
    for name, probes in checks.items():
        assert [probe["desired"] for probe in probes] == directions
        for probe in probes:
            assert probe["received"] == (probe["sent"] if name == "learned" else wiring[probe["sent"]])
            assert probe["matched"] == (probe["desired"] == probe["move"])
    assert [sum(probe["matched"] for probe in probes) for probes in checks.values()] == [10, 0, 10]


def test_site_serves_intro_and_direct_lab_links(tmp_path):
    (tmp_path / "index.html").write_text("<!doctype html><title>Common Signal</title>", encoding="utf-8")
    with TestClient(create_app(static=tmp_path)) as client:
        for path in ("/", "/lab", "/lab/"):
            response = client.get(path)
            assert response.status_code == 200
            assert response.headers["content-type"].startswith("text/html")
            assert "<title>Common Signal</title>" in response.text
        assert client.get("/api/health").json() == {"status": "ok"}
