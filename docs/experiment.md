# Learning navigation and communication

The scout learns which direction to try from six local features. These describe the adjacent tile, whether it has been visited, and its position relative to the visible target. The scout scores each direction using weights that start near zero and change after each observed move. Each candidate sees local geometry. The learning policy does not search the maze.

After choosing a direction, the scout sends one of four symbols. The rover receives only the symbol and chooses a move. The scout and rover keep separate tables. Both update from feedback on whether the rover moved as intended, with a small adjustment from the maze outcome. The symbols start with unassigned meanings.

The navigation policy gets positive feedback for reaching the target and visiting new tiles. It gets penalties for walls, repeated visits, and taking extra steps. A small relative-distance term uses horizontal plus vertical distance to the goal. It has no information about paths around walls. The navigator credits the move that actually happened, even when the rover misinterpreted the signal.

The maze generator checks connectivity and a five- to ten-move minimum route. That calculation supplies the turn budget and the shortest possible route shown in the UI. Neither agent uses it to choose moves or learn. Training and test layouts come from independent seeded streams, and a session never reuses a layout. While testing, the rover’s decoder, the scout’s encoder, and the navigator’s weights stay fixed. The scout still records where the rover has already been in that test.

During tests, the scout also tracks departures from each tile. If its preferred exit has been used and other exits are open, it lowers scores for repeatedly used exits. This local memory helps it backtrack out of a loop while the learned weights stay fixed. The rover still interprets the chosen signal with its own policy.

After a test, the lab runs 64 random walks with the same start, goal, walls, and turn limit. In a local check, 32 seeds each tried eight held-out layouts. The trained agents solved 234 of 256 before local exit memory and 246 of the same 256 with it. These results describe the simulated layouts and feedback used here.

## Exhibit comparison

The untrained pair uses a frozen copy of the same seed's initial scout and rover tables and navigation weights. It makes greedy choices from those initial weights. Each test starts from the same layout, start, goal, and turn cap with independent visitation memory. The two original trials advance one turn each until both have finished.

Afterward, the scrambled trial starts from the same initial maze state and runs the trained pair again. A seeded permutation changes every symbol at the communication channel, so the scout's table and the rover's decoder can be held fixed. The intact trace stays visible for comparison. Signal agreement is the fraction of a trial's turns on which the rover's chosen direction matched the scout's intent, including attempts that hit a wall.

The optional batch evaluates 32 additional distinct layouts against all three conditions. The channel permutation varies reproducibly across layouts. Each batch uses a separate random stream and leaves the live traces and policies fixed.

## Live recovery

Relearning starts from a copy of the trained pair. The scout updates the entry for the signal it sent. The rover updates the entry for the symbol it actually received. They receive feedback on whether their directions matched. Navigation weights and channel wiring stay fixed during recovery practice and testing. Practice ends after at least 160 turns and 24 consecutive updates with four agreed directions, or at the 800-turn cap.

The recovery test generates an unseen layout and runs both the original and adapted tables through the same scrambled channel. Both trials use a fresh local memory and fixed weights. Use the outcome and signal agreement together to distinguish communication recovery from solving the maze.
