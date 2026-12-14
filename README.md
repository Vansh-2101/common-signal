# Common Signal

Watch a scout and rover learn navigation and communication while trying random mazes.

1. **Start training** to watch the scout pick a direction, send a symbol, and learn from the rover’s actual move. Pause to step one move at a time or use faster training.
2. **Test on a fresh maze** after the first complete training maze. The untrained and trained pairs use the same layout, start, goal, and turn budget. Both sets of weights stay frozen.
3. **Scramble signals** after the comparison to rerun the trained pair on that layout with a remapped channel.
4. **Relearn live** to watch the pair adapt its signal tables while the scrambled wiring and navigation weights stay fixed. **Test recovery on a fresh maze** compares the old and adapted signal tables through the same fixed scramble, with learning off.

The dot check asks for the same ten directions each time. A green dot means the rover chose the direction that the scout intended. The graph, score tables, and optional 32-maze comparison live under **How it works**.

Runs use a fresh seed by default. **Repeat a run** accepts a previous seed. [Experiment design and results](docs/experiment.md)

## Run locally

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -e '.[test]'
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
.venv/Scripts/python.exe -m uvicorn syntheticworld.api:app --host 127.0.0.1 --port 8000
```

Open the [introduction](http://127.0.0.1:8000/) or go directly to [the lab](http://127.0.0.1:8000/lab). Run `.venv/Scripts/python.exe -m pytest -q` for the regression suite. Docker users can run `docker compose up --build`. Training lives in memory during a browser session.

## Deploy and update

Push the project to a GitHub repository on `main`. In Render, create a [Blueprint](https://render.com/docs/infrastructure-as-code) from the connected repository. The included `render.yaml` provisions one Free Docker web service. After the first deployment, open the public URL, follow **Open the live lab**, and try a training move. The health endpoint is `/api/health`.

For later changes, push a branch and open a pull request. GitHub runs the Python tests and frontend build. When the checks pass on `main`, Render automatically deploys the new version.

The free service sleeps after 15 minutes of inactivity. The next visit may take about a minute to load. Training runs are stored in memory and reset when the service restarts or redeploys. [Render free-tier limits](https://render.com/docs/free)
