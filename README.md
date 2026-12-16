# Common Signal

**An interactive experiment in how two agents learn to communicate.**

A scout can see the goal in a maze. A rover decides where to move from a single letter, A, B, C, or D. The agents learn through feedback. Once they have a working code, you can scramble the letters in transit and see whether they learn to coordinate again.

[Open Common Signal](https://common-signal.onrender.com/) · [Go straight to the lab](https://common-signal.onrender.com/lab)

## Try the experiment

1. **Train the agents.** Watch the scout send letters and the rover try moves. Pause and select **One move** to see what happens on a single turn.
2. **Compare before and after practice.** Run the untrained and trained pairs on the same fresh maze with learning paused.
3. **Scramble the letters.** Run the trained pair again on that maze with each letter remapped in transit.
4. **Relearn and test recovery.** Let the agents practice with the scramble in place. Then test the original and adapted codes on the same unseen maze.

The ten-dot check asks for the same ten directions, in the same order, after training, scrambling, and relearning. A green dot means the rover chose the direction the scout intended. The maze ends with **Goal reached** or **Time ran out**. Open **How it works** to inspect the score tables, accuracy graph, and move history.

## How the agents learn

The scout learns to pick a direction using nearby walls, visit history, and the direction of the goal. It then picks a letter from a score table. The rover reads that letter and uses its own table to pick a direction. Feedback updates the two choices used on that turn. During recovery, the agents adapt their signal tables while navigation weights and the scrambled channel stay fixed.

Each run starts from a seed. Use **Repeat a run** and follow the same steps to reproduce an experiment. [Experiment design and evaluation](docs/experiment.md)

## Run locally

Start the app with Docker from the repository root.

```sh
docker compose up --build
```

Open the [local site](http://127.0.0.1:8000/).

<details>
<summary>Run without Docker</summary>

Use Python 3.12 and Node.js 22. These commands are for Windows PowerShell.

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -e '.[test]'
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
.venv/Scripts/python.exe -m uvicorn syntheticworld.api:app --host 127.0.0.1 --port 8000
```

Run the Python test suite with `.venv/Scripts/python.exe -m pytest -q`.

</details>

## Stack and deployment

Python and Mesa run the simulation. FastAPI serves the simulation API and the React, TypeScript, and Recharts interface. GitHub Actions runs the Python tests and frontend build. The Docker service is deployed to Render using the [Blueprint](render.yaml).
