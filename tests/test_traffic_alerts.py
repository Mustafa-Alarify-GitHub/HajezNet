import unittest
from types import SimpleNamespace

from core.traffic_engine import AggregatorWorker


class TrafficAlertTests(unittest.TestCase):
    def setUp(self):
        self.settings = {"daily_cap_mb": 10, "spike_alert_threshold_kbps": 100}
        storage = SimpleNamespace(get_setting=self.settings.get)
        self.worker = AggregatorWorker(SimpleNamespace(storage=storage))
        self.alerts = []
        self.worker.quota_alert.connect(lambda alert, _: self.alerts.append(alert))

    def test_saved_thresholds_require_opt_in(self):
        self.worker._check_quotas((11 * 1024**2, 0), 101, 0)
        self.assertEqual(self.alerts, [])

    def test_alerts_can_be_enabled_and_disabled_independently(self):
        self.settings["daily_cap_alert_enabled"] = True
        self.worker._check_quotas((8 * 1024**2, 0), 101, 0)
        self.worker._check_quotas((10 * 1024**2, 0), 101, 0)
        self.worker._check_quotas((11 * 1024**2, 0), 101, 0)
        self.assertEqual(self.alerts, ["warning", "critical"])

        self.settings["daily_cap_alert_enabled"] = False
        self.settings["spike_alert_enabled"] = True
        self.worker._check_quotas((11 * 1024**2, 0), 80, 21)
        self.settings["spike_alert_enabled"] = False
        self.worker._check_quotas((11 * 1024**2, 0), 80, 21)
        self.assertEqual(self.alerts, ["warning", "critical", "spike"])
