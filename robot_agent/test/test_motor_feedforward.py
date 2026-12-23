"""Exercise the actual agent controller with hardware imports stubbed out."""

from collections import deque
import importlib.util
from pathlib import Path
import sys
import threading
import unittest
from unittest.mock import Mock, patch

from fossbot_bridge import protocol


def load_agent():
    path = Path(__file__).resolve().parents[1] / "fossbot_agent.py"
    spec = importlib.util.spec_from_file_location("calibration_test_agent", path)
    agent = importlib.util.module_from_spec(spec)
    original_path = list(sys.path)
    try:
        with patch.dict(sys.modules, {"lgpio": Mock(), "spidev": Mock(),
                                     "pinmap": Mock(), "protocol": protocol}):
            spec.loader.exec_module(agent)
    finally:
        sys.path[:] = original_path
    return agent


class FeedforwardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.agent = load_agent()

    def test_default_response_matches_previous_controller(self):
        a = self.agent
        for speed in (-.2, -.08, 0, .08, .2):
            for side in ("LEFT", "RIGHT"):
                actual = a.motor_feedforward(speed, getattr(a, f"MOTOR_FF_{side}_FORWARD"),
                                             getattr(a, f"MOTOR_FF_{side}_REVERSE"))
                self.assertAlmostEqual(actual, speed / a.MAX_LINEAR)

    def test_directional_friction_and_zero_target(self):
        f = self.agent.motor_feedforward
        self.assertEqual(f(0, (.1, 2), (.2, 3)), 0)
        self.assertAlmostEqual(f(.1, (.1, 2), (.2, 3)), .3)
        self.assertAlmostEqual(f(-.1, (.1, 2), (.2, 3)), -.5)

    def test_independent_models_reach_closed_loop_motor_output(self):
        a = self.agent
        hw = a.Hardware.__new__(a.Hardware)
        hw.lock = threading.Lock()
        hw.closed_loop = hw.motors_enabled = True
        hw.estop = False
        hw.target_l = hw.target_r = .1
        hw.des_l = hw.des_r = hw.corr_l = hw.corr_r = 0
        hw.enc_left = hw.enc_right = hw.ref_enc_l = hw.ref_enc_r = 0
        hw.set_motors = Mock()
        with patch.object(a, "MOTOR_FF_LEFT_FORWARD", (.02, 1)), \
                patch.object(a, "MOTOR_FF_RIGHT_FORWARD", (.03, 2)):
            hw.velocity_step(.001)  # Sub-tick position error is in the deadband.
        left, right = hw.set_motors.call_args.args
        self.assertAlmostEqual(left, .12)
        self.assertAlmostEqual(right, .23)

    def test_raw_geometry_is_unchanged_by_motor_tuning(self):
        a = self.agent
        hw = a.Hardware.__new__(a.Hardware)
        hw._hist = deque([(1.0, 0, 0)])
        hw.measure_speeds(1.2, 4, 4)
        self.assertAlmostEqual(hw.meas_l, hw.meas_r)


class AutoEnableTests(unittest.TestCase):
    def setUp(self):
        self.module = load_agent()
        self.agent = self.module.Agent.__new__(self.module.Agent)
        self.agent.auto_enable_host = "192.0.2.10"
        self.agent.auto_enable_inhibited = False
        self.agent.neutral_since = None
        self.agent.drive_lock = threading.Lock()
        self.agent.network_change = threading.Lock()
        self.agent.stop_drive = Mock()
        self.agent.hw = Mock(motors_enabled=False, estop=False,
                             last_command_t=0.0, supply_v=5.1)

    def send(self, time, speed=0.0):
        self.agent.handle_drive_command(
            {"type": protocol.CMD_TWIST, "a": speed, "b": 0.0}, time)

    def test_requires_neutral_link_after_boot_and_after_timeout(self):
        self.send(10.0, .1)
        self.send(10.2, .1)
        self.assertFalse(self.agent.hw.motors_enabled)
        self.agent.hw.set_twist.assert_not_called()
        self.send(10.3)
        self.send(10.6)
        self.assertTrue(self.agent.hw.motors_enabled)
        self.send(10.7, .1)
        self.agent.hw.set_twist.assert_called_once_with(.1, 0.0)
        self.send(11.5, .1)
        self.assertFalse(self.agent.hw.motors_enabled)
        self.agent.hw.set_twist.assert_called_once()

    def test_manual_disable_and_estop_prevent_auto_enable(self):
        self.send(10.0)
        self.send(10.3)
        self.assertTrue(self.agent.hw.motors_enabled)
        self.agent.handle_service({"op": "enable_motors", "enable": False})
        self.send(10.4)
        self.send(10.8)
        self.assertFalse(self.agent.hw.motors_enabled)
        self.agent.handle_service({"op": "estop", "engage": True})
        self.assertFalse(self.agent.handle_service({"op": "enable_motors", "enable": True})["ok"])


if __name__ == "__main__":
    unittest.main()
