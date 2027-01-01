<p align="center"><img src="frontend/public/logo.svg" width="92" alt=""></p>

<h1 align="center">StreamOps</h1>

<p align="center">A web app that plays data like a live stream, notices when a model gets worse, and trains it again by itself.</p>

<p align="center">
<a href="https://github.com/muhammadsaadjadoon/StreamOps/actions/workflows/ci.yml"><img src="https://github.com/muhammadsaadjadoon/StreamOps/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
<img src="https://img.shields.io/badge/Python-3.11%2B-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python">
<img src="https://img.shields.io/badge/FastAPI-Backend-009688?style=flat-square&logo=fastapi&logoColor=white" alt="FastAPI">
<img src="https://img.shields.io/badge/scikit--learn-ML-F7931E?style=flat-square&logo=scikitlearn&logoColor=white" alt="scikit-learn">
<img src="https://img.shields.io/badge/React-19-61DAFB?style=flat-square&logo=react&logoColor=111" alt="React">
<img src="https://img.shields.io/badge/TypeScript-Web%20app-3178C6?style=flat-square&logo=typescript&logoColor=white" alt="TypeScript">
</p>

![StreamOps: the world changes, your model should notice](docs/screenshots/readme-feature.png)

A model is trained once, but the world goes on. StreamOps plays a table row by row, as if it happened now. Every batch is predicted first, then the true answers arrive. Four copies of the same model run side by side:

- **Never updated:** trained once and left alone.
- **On a schedule:** trained again after a fixed number of rows.
- **Small updates:** learns a little from every batch (incremental learning).
- **On an alarm:** a detector watches the mistakes. When they become more frequent, a new model is trained. It takes over only if it beats the old one on the newest rows.

## What came out

Share of right answers in the whole stream:

| Stream | Never updated | On a schedule | Small updates | On an alarm | Most common answer |
|---|---:|---:|---:|---:|---:|
| Electricity | 71.0% | 75.6% | **77.9%** | 76.5% | 57.4% |
| Weather | 76.8% | 78.0% | **78.8%** | 78.0% | 68.7% |
| Deposits | 88.2% | **89.1%** | 88.4% | 88.7% | 88.2% |
| Machines | 59.8% | 80.4% | 81.7% | **81.8%** | 54.3% |

- **Care pays off.** On electricity, weather and the machines, every way of care is clearly better than none.
- **The alarm is as good as constant updates where changes are rare.** On the machines it needed 8 trainings, the small updates 151 updates, for the same result.
- **Small updates win when everything moves all the time.** They lead on electricity and weather.
- **The alarms are at the right places.** The machines have invented data with known changes. The rule changes at row 8,000, and the alarm came 100 rows later. At row 20,000 only the inputs change, and there was rightly no alarm.
- **The deposits show a trap.** Over the whole stream, no way is clearly better. But in the last quarter, a model that nobody touches is exactly as good as always saying “no” (72.4%), and the schedule reaches 76.1%.

All results are in [docs/REPORT.md](docs/REPORT.md).

## Start

You need Python 3.11 or newer. The web part is already built, so Node.js is not needed.

**Windows:** double-click `start_windows.bat`.

**Any system:**

```bash
git clone https://github.com/muhammadsaadjadoon/StreamOps.git
cd StreamOps
python run.py
```

The first start installs the Python packages and takes a few minutes. Then the app opens at http://localhost:8000. You can look around as a guest.

In VS Code, open the folder and press `Ctrl+Shift+B`.

## Tour

### Sign in

![The world changes, your model should notice](docs/screenshots/readme-signin.png)

**Play data like a live stream, catch a model that gets worse, and train it again.** Or continue as a guest.

### Overview

![Models are trained once, the world goes on](docs/screenshots/readme-overview.png)

**Four copies of a model predict every batch.** One is never touched, one learns a little, one is trained on a schedule, and one on an alarm.

### Ready

![Press play, the rows start to arrive](docs/screenshots/readme-ready.png)

**100 rows are learned, 900 more are waiting.** Choose a speed below.

### Monitor

![The first model is still good enough](docs/screenshots/readme-monitor.png)

**Right lately, alarm level, model in use, alarms.** What happened appears on the right.

### Predictions

![Every row, with the truth next to it](docs/screenshots/readme-predictions.png)

**900 rows, newest first.** Filter to only mistakes, or download all predictions and the log.

### Detector test

![Page-Hinkley is the fastest that you can trust here](docs/screenshots/readme-detector.png)

**Here the truth is known.** How fast and how calm is each detector?

## The app

| | |
|---|---|
| ![Alarms](docs/screenshots/02-alarms.png) **Alarms.** When the change began, what moved, and what the app did. | ![Columns](docs/screenshots/03-columns.png) **Columns.** Which inputs left their usual range, without any answers. |
| ![Versions](docs/screenshots/04-versions.png) **Model versions.** Old against new, and back again with one click. | ![Four ways](docs/screenshots/05-compare.png) **Four ways.** Quality, effort, and which differences could be luck. |
| ![Predictions](docs/screenshots/06-rows.png) **Predictions.** Every row, with the truth next to it. | ![Break it](docs/screenshots/07-break.png) **Break it.** Ruin a sensor, lose a column, or turn the rule round. |
| ![Connect](docs/screenshots/08-connect.png) **Connect.** Your own program sends rows and gets predictions. | ![Detector test](docs/screenshots/09-detectors.png) **Detector test.** How fast and how calm is each detector? |
| ![Overview](docs/screenshots/10-overview.png) **Overview.** All streams at once. | ![Dark](docs/screenshots/11-dark.png) **Dark colours.** |

The bar at the bottom plays, pauses and sets the speed. Click on any time in a chart, and the pages Monitor and Columns show that moment.

Also inside: late answers, five detectors with three levels, notifications, CSV downloads, a [report](docs/screenshots/12-report.png) to print, search with `Ctrl+K`, and profiles. A stream continues where it stopped, even after a restart of the program.

## Use your own data

CSV, Excel or Parquet, up to 100 MB, with at least 300 rows. The rows need an order: a date, a number, or the order of the file. The column to predict can have up to 12 different values. A number becomes “above or below the middle of the first rows”.

## API

Create a key under Account. The page Connect of each stream shows the code with your columns.

```python
import requests

URL = "http://localhost:8000/api/v1/streams/STREAM_ID"
KEY = {"Authorization": "Bearer YOUR_KEY"}

r = requests.post(f"{URL}/rows", headers=KEY, json={"rows": [{"column": "value"}]}).json()
print(r["results"][0]["prediction"])

# later, when the truth is known
requests.post(f"{URL}/answers", headers=KEY, json={"answers": {r["results"][0]["id"]: "yes"}})
```

When the recorded rows are through, answered rows from your program form new batches. They are scored, checked by the detector, and learned.

## Folders

```text
backend/streamops/
├── engine/
│   ├── stream.py    one step of the stream, alarms, versions, retraining
│   ├── detect.py    ADWIN, DDM, Page-Hinkley, fixed limit, and their test
│   ├── models.py    forest and logistic regression, both with small updates
│   ├── measure.py   scores, moved columns, comparison with ranges
│   └── data.py      reads tables and puts them in order
├── runner.py        plays streams in the background and saves them
└── api.py           accounts, streams, control, public API
backend/samples/     four streams (see data/README.md)
frontend/src/        React and TypeScript
scripts/             builds the samples and the numbers of the report
```

```bash
cd backend  && pip install -r requirements-dev.txt && python -m pytest   # 33 tests
cd frontend && npm ci && npm test                                        # 11 tests
python run.py --build                                                    # after changes in frontend/src
```

The detectors, the updating forest, and the trees’ weights are written in this project. The single trees and the logistic regression come from scikit-learn.

## Limits

- The stream is a simulation: recorded rows are played in their order. Live rows come in through the API.
- Detectors that read mistakes need the true answers. If they come late, the alarm comes late.
- The app predicts classes, not amounts.
- Four streams can play at the same time. The app is made for one computer, not for a cluster.

## Author

**Muhammad Saad Jadoon**, University of Haripur
[Portfolio](https://muhammadsaadjadoon.netlify.app) | [LinkedIn](https://www.linkedin.com/in/muhammad-saad-jadoon) | [GitHub](https://github.com/muhammadsaadjadoon)

© 2027 Muhammad Saad Jadoon. All rights reserved. This project is not open source.
