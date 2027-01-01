# Learning from a data stream

Lab problem 18: simulate data that arrives in real time. Update the model incrementally, detect when its performance decays, and trigger retraining automatically.

| Task | Where |
|---|---|
| Simulated live data | Section 1 and 2 |
| Incremental update | Section 3, “Small updates” |
| Detect performance decay | Sections 5 to 7 |
| Automatic retraining | Sections 3 and 4 |

## 1. Streams

| Stream | Rows | Learned at the start | Rows in a batch | Batches | Memory |
|---|---:|---:|---:|---:|---:|
| Electricity | 45,312 | 2,500 | 250 | 172 | 3,750 |
| Weather | 18,159 | 1,000 | 100 | 172 | 1,500 |
| Deposits | 41,188 | 2,500 | 250 | 155 | 3,750 |
| Machines | 24,000 | 1,500 | 150 | 150 | 2,250 |

- **Electricity** (real): will the power price in New South Wales be above its average of the last day? One row every half hour, 1996 to 1998.
- **Weather** (real): will it rain? One airfield in Nebraska, 1949 to 1999.
- **Deposits** (real): will a customer of a Portuguese bank open a deposit? Phone calls in order of date, 2008 to 2010. At the start, about 3% say yes, at the end about half.
- **Machines** (invented): will a machine fail? The rule changes at row 8,000 at once, and between rows 14,000 and 16,000 slowly. At row 20,000 only the load rises, and the rule stays.

Sources are in [data/README.md](../data/README.md).

## 2. The simulation

Each batch goes through the same steps (test, then train):

1. All rows of the batch are predicted. Nobody has seen their answers.
2. The answers arrive, in real life often later. Section 7 tests this.
3. The predictions are scored, the detector reads the mistakes, and the models may learn.

A test in the project uses answers that are pure chance. All four ways then get 50% right, so nothing leaks from the future.

## 3. Four ways to keep a model alive

- **Never updated:** trained once on the first rows.
- **On a schedule:** trained from the beginning every 10 batches, on the newest rows (column “Memory”).
- **Small updates:** the model is never trained from the beginning again. The forest plants three young trees after every batch, weighs all trees by their success on the newest rows, and removes the worst. Logistic regression takes a few gradient steps.
- **On an alarm:** a detector reads the mistakes. After an alarm, a new model learns from the rows since the change. It is tested on the newest rows, which neither model has learned from, and it takes over only if it is better.

Two rules make the alarm work in practice:

- **More rows.** Right after a change there are few rows. The training is repeated when there are twice as many.
- **No forgotten model.** A detector sees only a fall. A model that stays bad never falls again. So until the old level is back, a new model is tried from time to time, with longer and longer pauses.

The model is a forest of 30 trees, with the detector ADWIN at the normal level.

## 4. Results

Right answers in the whole stream:

| Stream | Never updated | On a schedule | Small updates | On an alarm | Most common answer |
|---|---:|---:|---:|---:|---:|
| Electricity | 71.0% | 75.6% | **77.9%** | 76.5% | 57.4% |
| Weather | 76.8% | 78.0% | **78.8%** | 78.0% | 68.7% |
| Deposits | 88.2% | **89.1%** | 88.4% | 88.7% | 88.2% |
| Machines | 59.8% | 80.4% | 81.7% | **81.8%** | 54.3% |

Right answers in the last quarter:

| Stream | Never updated | On a schedule | Small updates | On an alarm | Most common answer |
|---|---:|---:|---:|---:|---:|
| Electricity | 76.6% | 76.9% | **78.1%** | 76.5% | 56.7% |
| Weather | 75.0% | 76.0% | **77.1%** | 77.0% | 65.0% |
| Deposits | 72.4% | **76.1%** | 73.6% | 75.7% | 72.4% |
| Machines | 46.9% | **87.8%** | 87.5% | 84.5% | 52.8% |

Differences in points, with a 95% range. Blocks of 8 neighbouring batches were redrawn, because neighbouring batches are alike:

| Stream | Alarm against never | Alarm against schedule | Alarm against small updates | Small updates against never |
|---|---:|---:|---:|---:|
| Electricity | +5.5 (+2.8 to +8.3) | +0.9 (−0.9 to +2.9) | −1.5 (−3.1 to 0.0) | +7.0 (+4.2 to +9.7) |
| Weather | +1.2 (+0.3 to +2.3) | 0.0 (−0.9 to +1.1) | −0.8 (−1.5 to −0.1) | +2.1 (+1.2 to +3.0) |
| Deposits | +0.5 (−0.8 to +1.7) | −0.4 (−1.0 to +0.1) | +0.2 (−0.8 to +1.4) | +0.3 (0.0 to +0.4) |
| Machines | +21.9 (+14.6 to +28.4) | +1.4 (−0.7 to +4.0) | 0.0 (−1.2 to +1.7) | +21.9 (+13.9 to +29.1) |

Trainings or updates, and time to learn:

| Stream | On a schedule | Small updates | On an alarm | Alarms | Versions |
|---|---:|---:|---:|---:|---:|
| Electricity | 18 (1.9 s) | 173 (1.5 s) | 72 (3.8 s) | 34 | 41 |
| Weather | 18 (1.2 s) | 173 (1.9 s) | 4 (0.3 s) | 2 | 4 |
| Deposits | 16 (1.9 s) | 156 (3.8 s) | 29 (2.3 s) | 7 | 6 |
| Machines | 16 (1.3 s) | 151 (2.0 s) | 8 (1.0 s) | 2 | 7 |

- **Electricity:** prices move all the time. Small updates are best, and the alarm rings 34 times. Here the alarm way costs more computing than the others.
- **Weather:** changes are slow and small. All care helps a little. The alarm needed only 4 trainings.
- **Deposits:** most of the time, nearly everybody says no, so always saying “no” is hard to beat. At the end this changes. The model that nobody touches then says “no” to everybody. The schedule and the alarm are 3.8 and 3.4 points better in the last quarter. In the whole stream, the gain could be luck.
- **Machines:** without care, the model ends below the most common answer. The alarm gives the same result as constant updates, with 8 trainings.

**With logistic regression** instead of the forest:

| Stream | Never updated | On a schedule | Small updates | On an alarm | Most common answer |
|---|---:|---:|---:|---:|---:|
| Electricity | 69.8% | 76.5% | **78.1%** | 76.4% | 57.4% |
| Weather | 76.3% | **77.9%** | 76.0% | 77.8% | 68.7% |
| Deposits | 70.7% | 88.5% | **88.9%** | 88.4% | 88.2% |
| Machines | 59.6% | 81.1% | **85.0%** | 82.9% | 54.3% |

The order is not always the same. On the weather, small updates of a logistic regression are no better than no care at all. On the deposits, the frozen logistic regression breaks down completely.

**A simple rule that beats them all.** On electricity, repeating the answer of the last half hour is right in 85.3%. The models here see answers only after a whole batch of 250 rows, so they cannot use this. Žliobaitė (2013) describes this weakness and warns that on such data even random alarms can raise the score. So the electricity results say little about the quality of an alarm. The machines are the fairer test.

## 5. Are the alarms right?

Only the machines have known changes:

| Known change | Alarm | Estimated beginning | Mistakes before | Mistakes after |
|---|---:|---:|---:|---:|
| Row 8,000, at once | row 8,100 | row 7,996 | 15% | 50% |
| Rows 14,000 to 16,000, slowly | row 14,850 | row 14,306 | 16% | 26% |
| Row 20,000, only the inputs | none, rightly | | | |

There was no false alarm.

**Other detectors on the same streams** (right answers of the alarm way, number of alarms in brackets):

| Detector | Electricity | Weather | Deposits | Machines |
|---|---:|---:|---:|---:|
| ADWIN | 76.5% (34) | 78.0% (2) | 88.7% (7) | 81.8% (2) |
| Page-Hinkley | 76.1% (27) | 77.3% (4) | 88.4% (5) | 79.6% (2) |
| DDM | 77.0% (79) | 77.0% (25) | 89.2% (11) | 81.3% (6) |
| Fixed limit | 76.7% (14) | 77.8% (2) | 88.7% (6) | 80.3% (2) |
| Watch the inputs | 77.8% (39) | 77.5% (45) | 89.2% (28) | 66.4% (2) |

- Watching only the inputs fails on the machines: the rule changes at row 8,000, but every column looks the same. Its alarms come after row 20,000, where nothing is wrong.
- On the real streams, the inputs always move. So this detector rings very often, and it is nearly a schedule.
- DDM rings often on every real stream.

## 6. Test of the detectors

200 invented streams of mistakes, each with a change from 20% to 30% at row 2,000. False alarms are counted on streams without a change.

| Detector | Sensitivity | Changes found | Middle delay (rows) | False alarms in 10,000 rows |
|---|---|---:|---:|---:|
| ADWIN | calm | 100% | 912 | 0.00 |
| DDM | calm | 72% | 891 | 0.03 |
| Page-Hinkley | calm | 100% | 712 | 0.00 |
| Fixed limit | calm | 87% | 776 | 0.00 |
| ADWIN | normal | 100% | 496 | 0.00 |
| DDM | normal | 90% | 475 | 0.33 |
| Page-Hinkley | normal | 100% | 352 | 0.20 |
| Fixed limit | normal | 100% | 405 | 0.12 |
| ADWIN | eager | 100% | 272 | 0.14 |
| DDM | eager | 85% | 254 | 1.30 |
| Page-Hinkley | eager | 98% | 182 | 1.39 |
| Fixed limit | eager | 99% | 264 | 0.56 |

At the normal level, with harder changes:

| Detector | Small change, 20% to 25% | Slow change, 20% to 30% over 2,000 rows |
|---|---:|---:|
| ADWIN | 56% found, 1,792 rows | 100% found, 1,872 rows |
| DDM | 65% found, 910 rows | 86% found, 1,572 rows |
| Page-Hinkley | 98% found, 796 rows | 100% found, 1,260 rows |
| Fixed limit | 70% found, 952 rows | 98% found, 1,652 rows |

- **ADWIN** never misses this change and is almost never wrong, but it needs more rows. This is why it is the default.
- **Page-Hinkley** is faster and finds small changes best, with some false alarms.
- **DDM** misses changes and has the most false alarms at the normal level. When an alarm comes before the change, it starts again from zero.

Every detector buys speed with false alarms. In real streams, mistakes come in groups, so all of them ring more often than here.

## 7. When the answers come late

The machines again, with the forest:

| Answers late by | First alarm after the change at row 8,000 | On an alarm | Small updates | Never updated |
|---:|---:|---:|---:|---:|
| 0 rows | 100 rows | 81.8% | 81.7% | 59.8% |
| 300 rows | 400 rows | 81.2% | 80.7% | 59.8% |
| 750 rows | 850 rows | 79.9% | 79.4% | 59.8% |
| 1,500 rows | 1,600 rows | 79.1% | 76.6% | 59.8% |

The alarm cannot come before the answers. Each late batch costs about one batch of detection time, and every way of care loses.

## 8. Conclusion

1. A model in a changing world needs care. Without it, the loss on the machines was 22 points.
2. If changes are rare and sudden, train on an alarm. It is as good as constant updates, with few trainings, and every new version has a reason.
3. If everything moves all the time, use small updates. An alarm that always rings is only an expensive schedule.
4. Watch the mistakes, not only the inputs. Inputs can move without harm, and a rule can change without a trace in the inputs.
5. Look at the end of the stream, not only at the average.

## 9. Limits

- One order of rows means one run of history. The ranges cover the luck of the batches, not a different history.
- The settings (batches, memory, schedule) are defaults that depend on the number of rows. They were not tuned for each stream. A schedule with other distances would give other results.
- The times were measured on two cores and change from run to run.

## 10. Repeat it

```bash
cd backend
python ../scripts/make_results.py
```

This takes about five minutes on two cores.

## Sources

- A. Bifet, R. Gavaldà (2007). Learning from Time-Changing Data with Adaptive Windowing. SIAM International Conference on Data Mining.
- J. Gama, P. Medas, G. Castillo, P. Rodrigues (2004). Learning with Drift Detection. SBIA.
- E. S. Page (1954). Continuous Inspection Schemes. Biometrika 41.
- W. N. Street, Y. Kim (2001). A Streaming Ensemble Algorithm (SEA) for Large-Scale Classification. KDD.
- I. Žliobaitė (2013). How good is the Electricity benchmark for evaluating concept drift adaptation. arXiv 1301.3524.

© 2027 Muhammad Saad Jadoon. All rights reserved.
