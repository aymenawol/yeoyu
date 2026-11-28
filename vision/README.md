# vision/ (owner: Andre)

Python pipeline: crosswalk video in, `tracks.json` out (format in `../shared/tracks.example.json`).

Planned steps: calibrate the crosswalk (click its 4 corners, compute a homography from pixels to
meters), run YOLO with tracking, convert each person's foot point to crosswalk meters, smooth speed,
and write one JSON file per clip.
