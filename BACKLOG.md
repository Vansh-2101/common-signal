# Robot Protocol Lab review

## Learned navigation and workbench redesign

- [x] Replace the scout's built-in route choice with a policy that learns from local observations and real moves.
- [x] Keep learned symbol communication and freeze all learned weights during tests on fresh layouts.
- [x] Rebuild the interface around the existing dark maze board with a live move inspector and training controls above the board.
- [x] Verify the workflow and run a matched held-out comparison. Trained navigation solved 234 of 256 mazes. Initial navigation with the same trained communication code solved 42 of those same mazes.

## Baseline verified

Training now takes place in random mazes, with live signals, movement, and reward updates. The browser moved from training into an unseen maze, where the learned code stayed frozen. Four automated tests passed before the numbered review.

## Five completed passes

1. **Reproducibility.** Runs originally generated an implicit seed. The lab now offers an optional seed and displays the active seed. A test matched two seed-42 sessions advanced at different speeds. The browser showed seed 42 in training. Five tests passed.
2. **Fair fresh-maze evaluation.** The initial test used a larger and longer maze. Training and test mazes now share a difficulty range. The test gets its own random stream and excludes encountered layouts. Tests verified unchanged learning weights after a full maze and confirmed that extra training RNG draws leave the test layout unchanged. The browser showed a fresh seed-8 maze with a nine-move shortest route. Six tests passed.
3. **Readable feedback.** The message log showed directions and results without the scout’s intent. The latest turn now shows the desired direction, symbol, rover move, and result together. A regression test checked the desired direction against the planner and the browser displayed the explanation for an actual wall hit. Six tests passed.
4. **Random reference.** A test previously showed just the trained rover’s result. It now reports 64 random walks from the same start with the same goal and turn allowance. In the browser, seed 8 solved the maze in nine moves, while random movement solved it 4/64 times within the 24-turn allowance. Seven tests passed.
5. **Early testing.** The viewer previously had to wait for training to complete before seeing a test. After the first training maze, the user can pause, test the current code, and return to the same progress. In the browser, the early test preserved 22 training moves and one agreed direction across a test move and return. Eight tests passed.

The fixed scout path planner is part of the experiment. Results measure learned communication on that planner, and the random reference measures unguided movement on one sampled maze.
