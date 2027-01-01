# Data

The four streams are in `backend/samples`. `scripts/prepare_data.py` builds them.

| File | Rows | Predicts | Source |
|---|---:|---|---|
| `electricity.parquet` | 45,312 | `price_goes`, up or down | Power market of New South Wales, collected by M. Harries. From the [streaming data sets of scikit-multiflow](https://github.com/scikit-multiflow/streaming-datasets). |
| `weather.parquet` | 18,159 | `rain`, yes or no | Measurements of NOAA at Offutt Air Force Base in Bellevue, Nebraska, 1949 to 1999. From the same collection. |
| `deposits.parquet` | 41,188 | `subscribed`, yes or no | [Bank Marketing](https://archive.ics.uci.edu/dataset/222/bank+marketing), UCI Machine Learning Repository, CC BY 4.0. The file with all rows in order of date. |
| `machines.parquet` | 24,000 | `fails`, yes or no | Invented by `scripts/prepare_data.py`, with three known changes. |

**Electricity.** The source has no dates in this version, so the days are numbered from 1 to 944. All prices and demands are scaled from 0 to 1. “Up” means above the average price of the last 24 hours.

**Weather.** The source has no dates and no column names. The names follow the description of the data by its authors. The rows are only numbered.

**Deposits.** The length of the call was removed, because it is only known when the call is over.

The collection on GitHub does not name a licence for the first two files. Check this before you use them for anything other than study.

Please cite:

- M. Harries (1999). Splice-2 Comparative Evaluation: Electricity Pricing. University of New South Wales.
- R. Elwell, R. Polikar (2011). Incremental Learning of Concept Drift in Nonstationary Environments. IEEE Transactions on Neural Networks 22.
- S. Moro, P. Cortez, P. Rita (2014). A Data-Driven Approach to Predict the Success of Bank Telemarketing. Decision Support Systems 62.
