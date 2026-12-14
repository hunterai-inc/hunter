# Benchmark results

Command: `uv run python bench/run.py --seeds 50`
Date: 2026-12-13

```json
{
  "seeds": 50,
  "planted": [
    {
      "dimension": "industry",
      "value": "logistics",
      "found_strong": 40,
      "found_strong_or_preliminary": 49
    },
    {
      "dimension": "company_size",
      "value": "1-10",
      "found_strong": 43,
      "found_strong_or_preliminary": 47
    },
    {
      "dimension": "objection",
      "value": "implementation complexity",
      "found_strong": 49,
      "found_strong_or_preliminary": 50
    },
    {
      "dimension": "buying_reason",
      "value": "faster quoting",
      "found_strong": 50,
      "found_strong_or_preliminary": 50
    }
  ],
  "unplanted_comparisons": 1450,
  "unplanted_labelled_strong": 38,
  "unplanted_labelled_strong_or_preliminary": 113,
  "labelled_strong_on_fields_with_no_planted_pattern": 13,
  "note": "Values that share a field with a planted value (other industries, other company sizes) differ slightly from the rest by construction, and are counted here as unplanted."
}
```

This measures the counting and the statistics only. Each run builds an invented company
with four planted patterns and many fields with no effect. The sample's facts are
pre-extracted, so the benchmark says nothing about how well an agent reads conversations.
Other values of a field that holds a planted value differ slightly from the rest by
construction and are counted as unplanted.

Of the 13 strong labels on fields with no planted pattern, 9 were on `country`, 2 on
`amount_band`, 1 on `lead_source` and 1 on `pain`. Country belongs to the account, and each
invented company has only 60 accounts, so by chance a country can line up with a planted
industry or company size. Hunter compares deals as if each were independent and does not
untangle fields that move together. Read a strong pattern on an account-level field with
that in mind.
