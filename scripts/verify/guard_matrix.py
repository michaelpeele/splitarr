import services.scanner as scanner


class FakeJob:
    def __init__(self, expected):
        self.id = 99
        self.source_path = "/media/fake.mkv"
        self.episode_file_id = None
        self.expected_episodes = expected
        self.status = "pending"
        self.error_message = None
        self.detection_method = None
        self.split_points_json = "[]"
        self.selected_point = None


class FakeDb:
    def __init__(self):
        self.commits = 0

    def commit(self):
        self.commits += 1

    def get(self, model, ident):
        return None


class FakeThread:
    starts = []

    def __init__(self, target=None, daemon=None):
        self.target = target
        self.daemon = daemon

    def start(self):
        FakeThread.starts.append(self.target)


scanner.probe_file_info = lambda path: {"format": {"duration": 100.0}}
scanner.threading.Thread = FakeThread

results = []
for auto_split in (False, True):
    scanner.get_setting = lambda db, key, default=False, v=auto_split: v
    for expected in (1, 2, 3):
        for points in ([], [40.0]):
            FakeThread.starts.clear()
            scanner.detect_split_points = lambda path, duration, p=points: {
                "method": "test",
                "points": list(p),
            }
            job = FakeJob(expected)
            db = FakeDb()
            scanner.run_analysis(job, db)
            started = len(FakeThread.starts) == 1
            should_start = auto_split and expected == 2 and bool(points)
            assert started == should_start, (
                f"auto_split={auto_split} expected={expected} points={points} "
                f"started={started} expected_start={should_start}"
            )
            expected_status = "processing" if should_start else "awaiting_review"
            assert job.status == expected_status, f"bad status {job.status}"
            results.append((auto_split, expected, bool(points), started, job.status))

for row in results:
    print("auto_split=%s expected=%d points=%s thread=%s status=%s" % row)
print("GUARD_MATRIX_OK cases=%d" % len(results))
