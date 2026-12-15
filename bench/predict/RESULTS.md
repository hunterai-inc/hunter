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
      "seconds": 4.1,
      "under_60_seconds": true,
      "second_call_seconds": 0.08,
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
      "seconds": 50.0,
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
                "observed_rate": 0.0,
                "units": 1750,
                "yes": 0,
                "no": 1750
              },
              {
                "mean_estimate": 0.05,
                "observed_rate": 0.168,
                "units": 1749,
                "yes": 294,
                "no": 1455
              },
              {
                "mean_estimate": 0.057,
                "observed_rate": 0.071,
                "units": 1750,
                "yes": 125,
                "no": 1625
              },
              {
                "mean_estimate": 0.06,
                "observed_rate": 0.258,
                "units": 1749,
                "yes": 451,
                "no": 1298
              },
              {
                "mean_estimate": 0.066,
                "observed_rate": 0.0,
                "units": 1750,
                "yes": 0,
                "no": 1750
              },
              {
                "mean_estimate": 0.066,
                "observed_rate": 0.0,
                "units": 1749,
                "yes": 0,
                "no": 1749
              },
              {
                "mean_estimate": 0.067,
                "observed_rate": 0.305,
                "units": 1750,
                "yes": 533,
                "no": 1217
              },
              {
                "mean_estimate": 0.076,
                "observed_rate": 0.403,
                "units": 1749,
                "yes": 704,
                "no": 1045
              },
              {
                "mean_estimate": 0.091,
                "observed_rate": 0.482,
                "units": 1750,
                "yes": 843,
                "no": 907
              },
              {
                "mean_estimate": 0.108,
                "observed_rate": 0.537,
                "units": 1749,
                "yes": 939,
                "no": 810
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
                "observed_rate": 0.071,
                "units": 1750,
                "yes": 124,
                "no": 1626
              },
              {
                "mean_estimate": 0.048,
                "observed_rate": 0.136,
                "units": 1749,
                "yes": 238,
                "no": 1511
              },
              {
                "mean_estimate": 0.054,
                "observed_rate": 0.037,
                "units": 1750,
                "yes": 65,
                "no": 1685
              },
              {
                "mean_estimate": 0.054,
                "observed_rate": 0.0,
                "units": 1749,
                "yes": 0,
                "no": 1749
              },
              {
                "mean_estimate": 0.055,
                "observed_rate": 0.253,
                "units": 1750,
                "yes": 442,
                "no": 1308
              },
              {
                "mean_estimate": 0.063,
                "observed_rate": 0.14,
                "units": 1749,
                "yes": 244,
                "no": 1505
              },
              {
                "mean_estimate": 0.072,
                "observed_rate": 0.255,
                "units": 1750,
                "yes": 446,
                "no": 1304
              },
              {
                "mean_estimate": 0.081,
                "observed_rate": 0.288,
                "units": 1749,
                "yes": 504,
                "no": 1245
              },
              {
                "mean_estimate": 0.1,
                "observed_rate": 0.416,
                "units": 1750,
                "yes": 728,
                "no": 1022
              },
              {
                "mean_estimate": 0.403,
                "observed_rate": 0.628,
                "units": 1749,
                "yes": 1098,
                "no": 651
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
                "units": 1749,
                "yes": 138,
                "no": 1611
              },
              {
                "mean_estimate": 0.065,
                "observed_rate": 0.088,
                "units": 1750,
                "yes": 154,
                "no": 1596
              },
              {
                "mean_estimate": 0.079,
                "observed_rate": 0.096,
                "units": 1749,
                "yes": 168,
                "no": 1581
              },
              {
                "mean_estimate": 0.102,
                "observed_rate": 0.124,
                "units": 1750,
                "yes": 217,
                "no": 1533
              },
              {
                "mean_estimate": 0.135,
                "observed_rate": 0.152,
                "units": 1749,
                "yes": 265,
                "no": 1484
              },
              {
                "mean_estimate": 0.208,
                "observed_rate": 0.247,
                "units": 1750,
                "yes": 433,
                "no": 1317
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
                "units": 1750,
                "yes": 696,
                "no": 1054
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
(0.2623) may come from the overall rate being badly calibrated. Neither is a real B2B pipeline: the numbers show the method works on data
shaped like Hunter's, not how well it does on a company's own deals.
