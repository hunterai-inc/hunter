# Prediction benchmark results

Command: `uv run python bench/predict/run.py`
Date: 2026-12-15

```json
{
  "part_one_synthetic": {
    "seeds": 20,
    "worlds": {
      "planted_signal": {
        "15": {
          "runs": 20,
          "tier_used": {
            "none": 20,
            "T0": 0,
            "T1": 0,
            "T2": 0
          },
          "insufficient_data": 20,
          "labelled_backtested": 0,
          "mean_gap_to_true_chance": null,
          "brier_skill_of_tier_used": null
        },
        "30": {
          "runs": 20,
          "tier_used": {
            "none": 0,
            "T0": 7,
            "T1": 13,
            "T2": 0
          },
          "insufficient_data": 0,
          "labelled_backtested": 0,
          "mean_gap_to_true_chance": 0.1707,
          "brier_skill_of_tier_used": null
        },
        "60": {
          "runs": 20,
          "tier_used": {
            "none": 0,
            "T0": 2,
            "T1": 18,
            "T2": 0
          },
          "insufficient_data": 0,
          "labelled_backtested": 1,
          "mean_gap_to_true_chance": 0.1558,
          "brier_skill_of_tier_used": {
            "median": 0.0121,
            "min": -0.1941,
            "max": 0.2271,
            "runs_scored": 17
          }
        },
        "120": {
          "runs": 20,
          "tier_used": {
            "none": 0,
            "T0": 0,
            "T1": 0,
            "T2": 20
          },
          "insufficient_data": 0,
          "labelled_backtested": 0,
          "mean_gap_to_true_chance": 0.0973,
          "brier_skill_of_tier_used": {
            "median": 0.1891,
            "min": 0.1891,
            "max": 0.1891,
            "runs_scored": 1
          }
        },
        "300": {
          "runs": 20,
          "tier_used": {
            "none": 0,
            "T0": 0,
            "T1": 0,
            "T2": 20
          },
          "insufficient_data": 0,
          "labelled_backtested": 20,
          "mean_gap_to_true_chance": 0.0582,
          "brier_skill_of_tier_used": {
            "median": 0.1492,
            "min": 0.0758,
            "max": 0.2035,
            "runs_scored": 20
          }
        },
        "600": {
          "runs": 20,
          "tier_used": {
            "none": 0,
            "T0": 0,
            "T1": 0,
            "T2": 20
          },
          "insufficient_data": 0,
          "labelled_backtested": 20,
          "mean_gap_to_true_chance": 0.0508,
          "brier_skill_of_tier_used": {
            "median": 0.1314,
            "min": 0.1059,
            "max": 0.2109,
            "runs_scored": 20
          }
        }
      },
      "no_signal": {
        "15": {
          "runs": 20,
          "tier_used": {
            "none": 20,
            "T0": 0,
            "T1": 0,
            "T2": 0
          },
          "insufficient_data": 20,
          "labelled_backtested": 0,
          "mean_gap_to_true_chance": null,
          "brier_skill_of_tier_used": null
        },
        "30": {
          "runs": 20,
          "tier_used": {
            "none": 0,
            "T0": 20,
            "T1": 0,
            "T2": 0
          },
          "insufficient_data": 0,
          "labelled_backtested": 0,
          "mean_gap_to_true_chance": 0.0565,
          "brier_skill_of_tier_used": null
        },
        "60": {
          "runs": 20,
          "tier_used": {
            "none": 0,
            "T0": 5,
            "T1": 15,
            "T2": 0
          },
          "insufficient_data": 0,
          "labelled_backtested": 0,
          "mean_gap_to_true_chance": 0.0624,
          "brier_skill_of_tier_used": {
            "median": -0.063,
            "min": -0.1253,
            "max": 0.0606,
            "runs_scored": 6
          }
        },
        "120": {
          "runs": 20,
          "tier_used": {
            "none": 0,
            "T0": 3,
            "T1": 3,
            "T2": 14
          },
          "insufficient_data": 0,
          "labelled_backtested": 1,
          "mean_gap_to_true_chance": 0.0489,
          "brier_skill_of_tier_used": {
            "median": -0.0194,
            "min": -0.0483,
            "max": 0.0254,
            "runs_scored": 4
          }
        },
        "300": {
          "runs": 20,
          "tier_used": {
            "none": 0,
            "T0": 2,
            "T1": 2,
            "T2": 16
          },
          "insufficient_data": 0,
          "labelled_backtested": 0,
          "mean_gap_to_true_chance": 0.0374,
          "brier_skill_of_tier_used": {
            "median": -0.0065,
            "min": -0.036,
            "max": 0.0047,
            "runs_scored": 18
          }
        },
        "600": {
          "runs": 20,
          "tier_used": {
            "none": 0,
            "T0": 5,
            "T1": 2,
            "T2": 13
          },
          "insufficient_data": 0,
          "labelled_backtested": 0,
          "mean_gap_to_true_chance": 0.0241,
          "brier_skill_of_tier_used": {
            "median": -0.0066,
            "min": -0.0102,
            "max": 0.0035,
            "runs_scored": 15
          }
        }
      }
    },
    "false_alarms": {
      "15": 0,
      "30": 0,
      "60": 0,
      "120": 1,
      "300": 0,
      "600": 0
    },
    "leak": {
      "guard_excluded_final_value": true,
      "with_the_guard": {
        "T0": {
          "skill": null,
          "skill_interval": null
        },
        "T1": {
          "skill": 0.0317,
          "skill_interval": [
            -0.0333,
            0.091
          ]
        },
        "T2": {
          "skill": 0.1545,
          "skill_interval": [
            0.0994,
            0.2066
          ]
        }
      },
      "with_the_leak_let_through": {
        "T0": {
          "skill": null,
          "skill_interval": null
        },
        "T1": {
          "skill": 0.9979,
          "skill_interval": [
            0.9976,
            0.9982
          ]
        },
        "T2": {
          "skill": 0.9997,
          "skill_interval": [
            0.9996,
            0.9997
          ]
        }
      }
    },
    "timed": {
      "decided": 2000,
      "seconds": 4.2,
      "under_60_seconds": true,
      "second_call_seconds": 0.1,
      "second_call_reused_the_stored_result": true
    }
  },
  "part_two_bank_marketing": {
    "dataset": "UCI Bank Marketing (bank-full.csv), duration dropped",
    "rows": 45211,
    "sizes": {
      "100": {
        "runs": 20,
        "tier_used": {
          "none": 0,
          "T0": 6,
          "T1": 14,
          "T2": 0
        },
        "insufficient_data": 0,
        "labelled_backtested": 1,
        "mean_gap_to_true_chance": null,
        "brier_skill_of_tier_used": {
          "median": 0.1491,
          "min": 0.1491,
          "max": 0.1491,
          "runs_scored": 1
        }
      },
      "200": {
        "runs": 20,
        "tier_used": {
          "none": 0,
          "T0": 1,
          "T1": 12,
          "T2": 7
        },
        "insufficient_data": 0,
        "labelled_backtested": 1,
        "mean_gap_to_true_chance": null,
        "brier_skill_of_tier_used": {
          "median": 0.0245,
          "min": -0.0344,
          "max": 0.0783,
          "runs_scored": 9
        }
      },
      "400": {
        "runs": 20,
        "tier_used": {
          "none": 0,
          "T0": 0,
          "T1": 0,
          "T2": 20
        },
        "insufficient_data": 0,
        "labelled_backtested": 11,
        "mean_gap_to_true_chance": null,
        "brier_skill_of_tier_used": {
          "median": 0.0753,
          "min": -0.0304,
          "max": 0.3336,
          "runs_scored": 20
        }
      },
      "1000": {
        "runs": 20,
        "tier_used": {
          "none": 0,
          "T0": 0,
          "T1": 0,
          "T2": 20
        },
        "insufficient_data": 0,
        "labelled_backtested": 20,
        "mean_gap_to_true_chance": null,
        "brier_skill_of_tier_used": {
          "median": 0.1147,
          "min": 0.0751,
          "max": 0.2278,
          "runs_scored": 20
        }
      }
    },
    "whole_file": {
      "tier_used": "T2",
      "label": "backtested",
      "origins": 24,
      "resolved": 17495,
      "seconds": 50.4,
      "tiers": {
        "T0": {
          "brier": 0.1915,
          "brier_interval": [
            0.1872,
            0.196
          ],
          "log_loss": 0.62,
          "log_loss_interval": [
            0.6069,
            0.633
          ],
          "skill": null,
          "skill_interval": null,
          "verdict": "the overall rate, which the other tiers are compared with",
          "calibration": {
            "shown": true,
            "rows": [
              {
                "mean_estimate": 0.05,
                "observed_rate": 0.111,
                "units": 2296,
                "yes": 255,
                "no": 2041
              },
              {
                "mean_estimate": 0.051,
                "observed_rate": 0.113,
                "units": 1447,
                "yes": 164,
                "no": 1283
              },
              {
                "mean_estimate": 0.058,
                "observed_rate": 0.166,
                "units": 2718,
                "yes": 451,
                "no": 2267
              },
              {
                "mean_estimate": 0.066,
                "observed_rate": 0.096,
                "units": 5575,
                "yes": 533,
                "no": 5042
              },
              {
                "mean_estimate": 0.071,
                "observed_rate": 0.375,
                "units": 642,
                "yes": 241,
                "no": 401
              },
              {
                "mean_estimate": 0.079,
                "observed_rate": 0.381,
                "units": 1699,
                "yes": 647,
                "no": 1052
              },
              {
                "mean_estimate": 0.094,
                "observed_rate": 0.52,
                "units": 1511,
                "yes": 785,
                "no": 726
              },
              {
                "mean_estimate": 0.109,
                "observed_rate": 0.506,
                "units": 1607,
                "yes": 813,
                "no": 794
              }
            ]
          }
        },
        "T1": {
          "brier": 0.1662,
          "brier_interval": [
            0.1624,
            0.1701
          ],
          "log_loss": 0.5445,
          "log_loss_interval": [
            0.5331,
            0.5559
          ],
          "skill": 0.1321,
          "skill_interval": [
            0.1242,
            0.1404
          ],
          "verdict": "better than your overall rate",
          "calibration": {
            "shown": true,
            "rows": [
              {
                "mean_estimate": 0.042,
                "observed_rate": 0.074,
                "units": 1791,
                "yes": 132,
                "no": 1659
              },
              {
                "mean_estimate": 0.048,
                "observed_rate": 0.166,
                "units": 1773,
                "yes": 295,
                "no": 1478
              },
              {
                "mean_estimate": 0.054,
                "observed_rate": 0.086,
                "units": 4857,
                "yes": 417,
                "no": 4440
              },
              {
                "mean_estimate": 0.061,
                "observed_rate": 0.143,
                "units": 898,
                "yes": 128,
                "no": 770
              },
              {
                "mean_estimate": 0.064,
                "observed_rate": 0.134,
                "units": 1198,
                "yes": 161,
                "no": 1037
              },
              {
                "mean_estimate": 0.072,
                "observed_rate": 0.269,
                "units": 1800,
                "yes": 484,
                "no": 1316
              },
              {
                "mean_estimate": 0.081,
                "observed_rate": 0.269,
                "units": 1687,
                "yes": 454,
                "no": 1233
              },
              {
                "mean_estimate": 0.101,
                "observed_rate": 0.419,
                "units": 1772,
                "yes": 742,
                "no": 1030
              },
              {
                "mean_estimate": 0.408,
                "observed_rate": 0.626,
                "units": 1719,
                "yes": 1076,
                "no": 643
              }
            ]
          }
        },
        "T2": {
          "brier": 0.1413,
          "brier_interval": [
            0.1386,
            0.1442
          ],
          "log_loss": 0.4466,
          "log_loss_interval": [
            0.4386,
            0.4549
          ],
          "skill": 0.2623,
          "skill_interval": [
            0.2514,
            0.2733
          ],
          "verdict": "better than your overall rate",
          "calibration": {
            "shown": true,
            "rows": [
              {
                "mean_estimate": 0.03,
                "observed_rate": 0.059,
                "units": 1750,
                "yes": 103,
                "no": 1647
              },
              {
                "mean_estimate": 0.049,
                "observed_rate": 0.079,
                "units": 1763,
                "yes": 139,
                "no": 1624
              },
              {
                "mean_estimate": 0.065,
                "observed_rate": 0.09,
                "units": 1862,
                "yes": 167,
                "no": 1695
              },
              {
                "mean_estimate": 0.08,
                "observed_rate": 0.097,
                "units": 1633,
                "yes": 158,
                "no": 1475
              },
              {
                "mean_estimate": 0.102,
                "observed_rate": 0.12,
                "units": 1769,
                "yes": 213,
                "no": 1556
              },
              {
                "mean_estimate": 0.135,
                "observed_rate": 0.154,
                "units": 1724,
                "yes": 266,
                "no": 1458
              },
              {
                "mean_estimate": 0.208,
                "observed_rate": 0.247,
                "units": 1747,
                "yes": 432,
                "no": 1315
              },
              {
                "mean_estimate": 0.313,
                "observed_rate": 0.35,
                "units": 1749,
                "yes": 612,
                "no": 1137
              },
              {
                "mean_estimate": 0.403,
                "observed_rate": 0.398,
                "units": 1749,
                "yes": 696,
                "no": 1053
              },
              {
                "mean_estimate": 0.631,
                "observed_rate": 0.631,
                "units": 1749,
                "yes": 1103,
                "no": 646
              }
            ]
          }
        }
      }
    }
  }
}
```

Numbers only: no row, name or value from any dataset. Part 1 is invented deals with known
chances. Part 2 is UCI Bank Marketing (CC BY 4.0), bank telemarketing calls from 2008 to 2010, with
`duration` dropped. The bank file's success rate drifts over time, so part of T2's Brier skill
(0.2623) may come from the overall rate being badly calibrated: the base-rate tier's eight calibration rows
estimated 0.05 to 0.109 against observed rates from 0.096 to 0.52. Neither is a real B2B pipeline: the numbers show the method works on data
shaped like Hunter's, not how well it does on a company's own deals.

Calibration rows keep equal estimates together (method `predict-2`). An earlier run split a run of
equal estimates by outcome, which showed base-rate rows with an observed rate of 0.0 that were an
artefact of the sort; the scores themselves did not change.
