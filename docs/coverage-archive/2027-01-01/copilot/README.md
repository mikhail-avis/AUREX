# Copilot scratch review handoff

Baseline f46713096b2f99c1cc1a0dc89e5696e3994e66b2. Candidate status only; Windows verification and integration not done.

- Persistent scheduler critical cap, sequence Nexus,Nexus,Venture,Nexus,Nexus, with service times 1ms/13ms: Copilot reported 1/1 focused test. Exact diff from the owner's pasted message is preserved as a text patch.
- Accounting 100,000,000 cents maximum for each of revenue, expenditure, fees, 100,000,001 refused: Copilot reported 10/10 focused accounting tests after isolated venv dependency repair. Exact inserted tests from owner report are preserved below.
- Repeated engineering handovers and restart: Copilot reported two focused tests passing after strengthening exhausted attempt limit (attempt 2 unavailable; state failed and slot released; attempt 3 denied). Original 41-line version was superseded by 96 inserted lines; full final artifact was not supplied locally, so not reconstructed.
- Day jobs A–H: 5 new synthetic tests and 3 mutation detections across four review candidates and one roadmap audit; F–H 11 new tests (file boundary 5, return integrity 5, permission 1). Eight jobs total, seven review candidates, one audit. Linux suite had dependency/integration blockers; no claim of full suite acceptance. Original exports linked from README.

## Accounting test-only additions (owner-supplied excerpt, not full-index export)

```python
    def test_revenue_settlement_maximum(self):
        from dataclasses import replace
        row = self.read(replace(self.entry, revenue=100_000_000))
        self.assertEqual(row["verified_revenue_cents"], 100_000_000)
        self.assertEqual(row["verified_net_profit_cents"], 99_999_875)
        with self.assertRaises(Denied):
            self.read(replace(self.entry, revenue=100_000_001))

    def test_expenditure_settlement_maximum(self):
        from dataclasses import replace
        row = self.read(replace(self.entry, expenditure=100_000_000))
        self.assertEqual(row["actual_expenditure_cents"], 100_000_000)
        self.assertEqual(row["verified_net_profit_cents"], -99_999_905)
        with self.assertRaises(Denied):
            self.read(replace(self.entry, expenditure=100_000_001))

    def test_fees_settlement_maximum(self):
        from dataclasses import replace
        row = self.read(replace(self.entry, fees=100_000_000))
        self.assertEqual(row["actual_fees_cents"], 100_000_000)
        self.assertEqual(row["verified_net_profit_cents"], -100_000_020)
        with self.assertRaises(Denied):
            self.read(replace(self.entry, fees=100_000_001))
```

Reported command: PYTHONPATH=src /tmp/aurex-accounting-venv/bin/python -m unittest discover -s tests -p 'test_accounting.py' -v; 10 tests passed.
