import unittest
from services.migrations.msc_migration_read_workers import ordered_read_map, read_worker_count


class ReadWorkerTests(unittest.TestCase):
    def test_host_and_memory_caps(self):
        self.assertEqual(read_worker_count('auto', items=100, bytes_per_worker=64, cpu_limit=12, memory_available=256), 4)
        self.assertEqual(read_worker_count('20', items=3, bytes_per_worker=64, cpu_limit=12, memory_available=10000), 3)

    def test_unknown_memory_fails_to_serial(self):
        self.assertEqual(read_worker_count('auto', items=100, bytes_per_worker=64, cpu_limit=12, memory_available=None), 1)

    def test_serial_and_parallel_results_match(self):
        work = list(range(20))
        expected = ordered_read_map(lambda x: x*x, work, workers=1)
        self.assertEqual(ordered_read_map(lambda x: x*x, work, workers=4), expected)

    def test_errors_propagate(self):
        with self.assertRaises(ZeroDivisionError):
            ordered_read_map(lambda x: 10//x, [1, 0, 2], workers=2)
        with self.assertRaises(ValueError):
            read_worker_count('0', items=2, bytes_per_worker=10, cpu_limit=2, memory_available=100)


if __name__ == '__main__':
    unittest.main()
