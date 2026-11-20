import services.splitter as splitter


class FakeSession:
    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


fake = FakeSession()
splitter.SessionLocal = lambda: fake
splitter._run_split = lambda session, job_id: True

result = splitter.run_split(999)
assert result is True
assert fake.closed is True, "db=None must close its own session"

passed = FakeSession()
splitter.SessionLocal = lambda: (_ for _ in ()).throw(
    AssertionError("SessionLocal must not be called when db is provided")
)
result = splitter.run_split(999, db=passed)
assert result is True
assert passed.closed is False, "caller-provided session must not be closed"

print("SESSION_OWNERSHIP_OK")
