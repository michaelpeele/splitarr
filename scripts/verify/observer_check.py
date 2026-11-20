import os

assert os.getenv("SPLITARR_ENABLE_WATCHDOG") == "1"

from services import watcher

watcher.start_watchers()
observer = watcher.manager._observer
assert observer is not None, "observer not created"
assert observer.is_alive(), "observer not running"
assert observer.daemon is True, "observer should be daemon"

emitters = list(observer.emitters)
assert len(emitters) == 1, f"expected 1 watched folder, got {len(emitters)}"
print("OBSERVER_OK path=%s" % emitters[0].watch.path)
