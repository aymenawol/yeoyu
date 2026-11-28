# Buldak Safe Crossing

**Team Buldak — DRUIC–UNLV Global AI Innovation Challenge (Korea–U.S.), final on January 5, 2027 at UNLV.**
Project title: *AI-Powered Integrated Traffic Signal Optimization System*.

## The problem

Crosswalk signals are timed for an average walker. Older people, wheelchair users, people with
canes or strollers, and children often walk slower than that, so the light changes while they are
still in the road. Las Vegas is one of the most dangerous U.S. metros for pedestrians, and in Korea
older people make up a large share of pedestrian deaths. Existing "smart" signals mostly count
cars to cut congestion; they do not look at who is actually crossing.

## What we are building

A crosswalk signal that adapts to the people in it:

1. **See** — a camera and an AI vision model (YOLO detection + tracking) follow each person on the
   crosswalk and measure how fast they are walking.
2. **Decide** — if someone will not reach the far curb before the light changes, the signal adds a
   few seconds, up to a safe cap. If nobody needs it, drivers do not wait.
3. **Recommend** — over time, crosswalks where extra time keeps hitting the cap are flagged for a
   physical fix (pedestrian refuge island, curb extensions to shorten the crossing, or a head start
   for walkers), because timing alone cannot make them safe.

We prove it two ways:

- **Real video:** the vision model running on crosswalk footage from Las Vegas and Daejeon.
- **Simulation:** a 2D intersection that runs the same simulated hours under three controllers —
  fixed timing, push-button (actuated), and our adaptive controller — and compares how many people
  are left in the road, the safety margin, and the delay added for cars.

## How the repo is laid out

One repo, two parts that meet at a small JSON file format:

| Folder | What | Stack | Owner |
|---|---|---|---|
| `vision/` | Detect and track people in crosswalk video; write per-frame tracks | Python, Ultralytics YOLO, OpenCV | Andre |
| `web/` | Signal controller, 2D simulation, demo screen, crosswalk report | TypeScript, React, Vite | Aymen |
| `shared/` | The track format both sides agree on (`tracks.example.json`) | JSON | Both |
| `docs/` | Midterm notes, results, presentation material | Markdown | Everyone |

Video files are **not** committed (see `.gitignore`); share them through the team drive and blur
faces before sharing.

## The contract between `vision/` and `web/`

`vision/` outputs one JSON file per clip. `web/` plays the clip, draws the tracks, and feeds them to
the controller. See [`shared/tracks.example.json`](shared/tracks.example.json):

- `pos_m` — distance walked along the crosswalk, in meters from the starting curb
- `speed_mps` — smoothed walking speed, meters per second
- `dir` — `1` or `-1`, which curb they started from

## Team

- **Aymen, Andre (UNLV):** build the system (split above).
- **Seongha, Jaein, Yuna, Min (Korea):** problem research and Korean data, Daejeon footage,
  cost and feasibility estimate, presentation.
