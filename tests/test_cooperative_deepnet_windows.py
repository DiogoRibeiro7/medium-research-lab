"""Synthetic tests of the forecast time and score contracts."""

import runpy
import unittest
from pathlib import Path

STUDY = (
    Path(__file__).resolve().parents[1]
    / "studies/machine-learning/cooperative-deepnet-load-forecasting"
)
MODEL = runpy.run_path(str(STUDY / "windows.py"))
COUNTRIES = ("FR", "ES", "IT", "DE")
HOUR = 3600
DAY = 24 * HOUR
ORIGIN = 10 * DAY


def panel() -> dict[str, dict[int, float | None]]:
    """Construct distinct country-hour values that expose ordering errors."""
    return {
        country: {
            timestamp: float(timestamp // HOUR + index * 1000)
            for timestamp in range(ORIGIN - 168 * HOUR, ORIGIN + 2 * DAY, HOUR)
        }
        for index, country in enumerate(COUNTRIES)
    }


class WindowTests(unittest.TestCase):
    def test_exact_origin_and_seasonality(self) -> None:
        data = panel()
        days = list(MODEL["iter_forecast_days"](data, ORIGIN, ORIGIN + DAY))
        self.assertEqual(len(days), 1)
        day = days[0]
        self.assertEqual(day.origin, ORIGIN)
        self.assertEqual(len(day.history), 168)
        self.assertEqual(len(day.target), 24)
        self.assertEqual(day.history[-1][0], ORIGIN // HOUR - 1)
        self.assertEqual(day.target[0][0], ORIGIN // HOUR)
        self.assertEqual(day.target[-1][3], ORIGIN // HOUR + 23 + 3000)
        self.assertEqual(MODEL["seasonal_prediction"](day.history, 168), day.history[:24])
        self.assertEqual(MODEL["seasonal_prediction"](day.history, 24), day.history[-24:])

    def test_future_values_cannot_change_history(self) -> None:
        data = panel()
        before = next(MODEL["iter_forecast_days"](data, ORIGIN, ORIGIN + DAY))
        data["FR"][ORIGIN] = 123456.0
        after = next(MODEL["iter_forecast_days"](data, ORIGIN, ORIGIN + DAY))
        self.assertEqual(before.history, after.history)
        self.assertNotEqual(before.target, after.target)

    def test_missing_and_invalid_load_reject_day(self) -> None:
        data = panel()
        del data["FR"][ORIGIN - HOUR]
        data["ES"][ORIGIN + HOUR] = float("nan")
        data["IT"][ORIGIN + 2 * HOUR] = -1.0
        day = next(MODEL["iter_forecast_days"](data, ORIGIN, ORIGIN + DAY))
        self.assertEqual(day, MODEL["RejectedDay"](ORIGIN, 1, 2))

    def test_half_open_midnight_and_country_contract(self) -> None:
        data = panel()
        days = list(MODEL["iter_forecast_days"](data, ORIGIN, ORIGIN + 2 * DAY))
        self.assertEqual([day.origin for day in days], [ORIGIN, ORIGIN + DAY])
        with self.assertRaises(ValueError):
            list(MODEL["iter_forecast_days"](data, ORIGIN + HOUR, ORIGIN + DAY))
        del data["DE"]
        with self.assertRaises(ValueError):
            list(MODEL["iter_forecast_days"](data, ORIGIN, ORIGIN + DAY))

    def test_normalised_loss_equal_weights(self) -> None:
        prediction = ((1.0, 2.0, 3.0, 4.0),) * 24
        target = ((0.0, 0.0, 0.0, 0.0),) * 24
        score = MODEL["normalized_day_mae"](prediction, target, (1.0, 1.0, 3.0, 2.0))
        self.assertAlmostEqual(score, 1.5)
        with self.assertRaises(ValueError):
            MODEL["normalized_day_mae"](prediction, target, (0.0, 1.0, 1.0, 1.0))
        with self.assertRaises(ValueError):
            MODEL["normalized_day_mae"](prediction[:-1], target, (1.0,) * 4)


if __name__ == "__main__":
    unittest.main()
