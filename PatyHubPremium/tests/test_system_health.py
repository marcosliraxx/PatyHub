"""GesTIX health adaptation; no physical Windows access or disk mutation."""
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from patyhub import assistant_telemetry, system_health
from patyhub.resource_manager import hardware


class SystemHealthTest(unittest.TestCase):
    def test_windows_cpu_kernel_already_contains_idle(self):
        # Simulated native FILETIME values; verify actual source-derived
        # algorithm and high/low-word conversion, not an API network test.
        def get_times(idle, kernel, user):
            for ptr, hi, lo in ((idle, 1, 100), (kernel, 2, 200), (user, 0, 30)):
                ptr._obj.hi = hi
                ptr._obj.lo = lo
            return 1
        win = SimpleNamespace(kernel32=SimpleNamespace(GetSystemTimes=get_times))
        with patch('ctypes.windll', win, create=True):
            self.assertEqual(system_health._windows_cpu_ticks(),
                             ((2 << 32) + 230, (1 << 32) + 100))

    def test_differential_cpu_unknown_first_and_reset(self):
        sampler = system_health.SystemMetrics()
        samples = [(100, 50), (200, 70), (200, 70), None, (400, 90),
                   (480, 89), (500, 140), (600, 140), (700, 240)]
        with patch.object(system_health, '_cpu_ticks', side_effect=samples):
            self.assertEqual([sampler.cpu() for _ in samples],
                             [None, 80.0, None, None, None, None, None, 100.0, 0.0])

    def test_windows_physical_memory_no_other_fields(self):
        def get_memory(ptr):
            st = ptr._obj
            self.assertGreater(st.dwLength, 0)
            st.ullTotalPhys = 16 * 1073741824
            st.ullAvailPhys = 12 * 1073741824
            st.ullTotalPageFile = 99  # irrelevant, must not be exported
            return 1
        win = SimpleNamespace(kernel32=SimpleNamespace(GlobalMemoryStatusEx=get_memory))
        with patch('ctypes.windll', win, create=True):
            total, avail = system_health._windows_memory()
        with patch.object(system_health.os, 'name', 'nt'), patch.object(system_health, '_windows_memory', return_value=(total, avail)):
            self.assertEqual(system_health.memory(), {'total':total,'available':avail,'used':total-avail,'percent':25.0})

    def test_memory_invalid_values_are_unknown(self):
        with patch.object(system_health.os, 'name', 'nt'):
            for value in (None, (0, 0), (100,-1), (100,101)):
                with patch.object(system_health, '_windows_memory', return_value=value):
                    self.assertIsNone(system_health.memory())

    def test_windows_fixed_drives_only_and_private_labels_not_returned(self):
        # A removable, C fixed, D CD, E network, F fixed.
        mask = sum(1 << i for i in (0, 2, 3, 4, 5))
        types = {'A:\\':2,'C:\\':3,'D:\\':5,'E:\\':4,'F:\\':3}
        win = SimpleNamespace(kernel32=SimpleNamespace(
            GetLogicalDrives=lambda:mask, GetDriveTypeW=lambda drive:types[drive]))
        with patch('ctypes.windll', win, create=True):
            self.assertEqual(system_health._windows_fixed_roots(), ['C:\\','F:\\'])
        with patch.object(system_health, '_fixed_roots', return_value=['private-fixed-root-a','private-fixed-root-b']), \
             patch.object(system_health.shutil, 'disk_usage', side_effect=[
                 SimpleNamespace(total=100,used=25),SimpleNamespace(total=300,used=175)]):
            d=system_health.fixed_disk_usage()
        self.assertEqual(d, {'percent':50.0,'used':200,'total':400,'measured_drives':2,'complete':True})
        self.assertNotIn('private-fixed-root',repr(d))

    def test_partial_drive_coverage_labeled(self):
        with patch.object(system_health, '_fixed_roots', return_value=['a','b','c']), \
             patch.object(system_health.shutil, 'disk_usage', side_effect=[
                 OSError('not measured'),SimpleNamespace(total=100,used=50),SimpleNamespace(total=0,used=0)]):
            self.assertEqual(system_health.fixed_disk_usage(),
                             {'percent':50.0,'used':50,'total':100,'measured_drives':1,'complete':False})
        with patch.object(system_health, '_fixed_roots', return_value=[]):
            self.assertIsNone(system_health.fixed_disk_usage())

    def test_current_local_and_hosted_contracts_not_expanded(self):
        # Existing local telemetry shape remains exact; disk measurement isn't
        # activated implicitly by opening resources or assistant status.
        with patch.object(assistant_telemetry, 'hardware', return_value={
                'ram_bytes':100,'ram_available_bytes':25}), \
             patch.object(assistant_telemetry._metrics, 'cpu', return_value=20.0), \
             patch.object(system_health, 'fixed_disk_usage') as disks:
            self.assertEqual(assistant_telemetry.snapshot('.'),
                             {'cpu_percent':20.0,'ram_bytes':100,'ram_available_bytes':25})
            disks.assert_not_called()
        # Compatibility data continues measuring only the existing profile
        # directory's free bytes, not all fixed disks.
        with patch.object(system_health, 'memory', return_value={'total':100,'available':25}), \
             patch.object(system_health, 'fixed_disk_usage') as disks, \
             patch('patyhub.resource_manager.shutil.disk_usage', return_value=SimpleNamespace(free=40)):
            h = hardware(Path('.'))
            self.assertEqual((h['ram_bytes'],h['ram_available_bytes'],h['disk_free_bytes']),(100,25,40))
            self.assertNotIn('disk',h)
            disks.assert_not_called()


if __name__ == '__main__':
    unittest.main()
