"""Isolated single-use budget/group guard; an approved remote claim is a separate prerequisite."""
import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path

MAX_GROUPS = 100
MAX_MICROS = 3_000_000
ID = re.compile(r'^[0-9a-f]{64}$')

class PilotStop(RuntimeError):
    pass

class PilotBudget:
    def __init__(self, file, run, attempt):
        if not isinstance(run, str) or not run.isdecimal() or attempt != '1':
            raise PilotStop('invalid_run_or_rerun')
        self.path = Path(file).resolve()
        self.run = run

    @classmethod
    def initialize(cls, file, run, attempt, cohort):
        if not 1 <= len(cohort) <= MAX_GROUPS or len(set(cohort)) != len(cohort) or not all(
            isinstance(g, str) and ID.fullmatch(g) for g in cohort
        ):
            raise PilotStop('invalid_cohort')
        guard = cls(file, run, attempt)
        try:
            with guard.path.open('xb'):
                pass
        except FileExistsError as exc:
            raise PilotStop('pilot_already_initialized') from exc
        with guard._transaction() as db:
            db.execute('CREATE TABLE pilot (run TEXT PRIMARY KEY, closed INTEGER NOT NULL DEFAULT 0)')
            db.execute('INSERT INTO pilot(run) VALUES (?)', (run,))
            db.execute('CREATE TABLE scope (group_id TEXT PRIMARY KEY)')
            db.executemany('INSERT INTO scope VALUES (?)', [(g,) for g in cohort])
            db.execute('CREATE TABLE charges (id INTEGER PRIMARY KEY, group_id TEXT NOT NULL, reserved INTEGER NOT NULL, actual INTEGER)')
        return guard

    @contextmanager
    def _transaction(self):
        try:
            db = sqlite3.connect(self.path.as_uri() + '?mode=rw', uri=True, timeout=3)
            try:
                db.execute('BEGIN IMMEDIATE')
                yield db
                db.commit()
            except BaseException:
                db.rollback()
                raise
            finally:
                db.close()
        except sqlite3.Error as exc:
            raise PilotStop('pilot_ledger_unavailable') from exc

    def _check(self, db):
        if db.execute('SELECT run, closed FROM pilot').fetchall() != [(self.run, 0)]:
            raise PilotStop('pilot_not_active')

    def check_group(self, group_id):
        if not isinstance(group_id, str) or not ID.fullmatch(group_id):
            raise PilotStop('group_not_in_pilot')
        with self._transaction() as db:
            self._check(db)
            if not db.execute('SELECT 1 FROM scope WHERE group_id=?', (group_id,)).fetchone():
                raise PilotStop('group_not_in_pilot')

    def reserve(self, group_id, micros):
        if type(micros) is not int or not 0 < micros <= MAX_MICROS:
            raise PilotStop('invalid_reservation')
        with self._transaction() as db:
            self._check(db)
            if not db.execute('SELECT 1 FROM scope WHERE group_id=?', (group_id,)).fetchone():
                raise PilotStop('group_not_in_pilot')
            total = db.execute('SELECT COALESCE(SUM(COALESCE(actual, reserved)), 0) FROM charges').fetchone()[0]
            if total + micros > MAX_MICROS:
                raise PilotStop('pilot_budget_cap')
            return db.execute('INSERT INTO charges(group_id, reserved) VALUES (?, ?)', (group_id, micros)).lastrowid

    def reconcile(self, reservation, micros):
        """Never refund an unknown request; mismatched accounting closes the pilot."""
        with self._transaction() as db:
            self._check(db)
            row = db.execute('SELECT reserved, actual FROM charges WHERE id=?', (reservation,)).fetchone()
            if not row or row[1] is not None:
                raise PilotStop('reservation_not_open')
            if type(micros) is not int or micros < 0 or micros > row[0]:
                db.execute('UPDATE pilot SET closed=1')
                if type(micros) is int and micros > row[0]:
                    db.execute('UPDATE charges SET actual=? WHERE id=?', (micros, reservation))
                keep_reserve = True
            else:
                db.execute('UPDATE charges SET actual=? WHERE id=?', (micros, reservation))
                keep_reserve = False
        if keep_reserve:
            raise PilotStop('usage_unknown_or_exceeds_reservation')

    def summary(self):
        """Aggregate accounting; never return input data or credentials."""
        with self._transaction() as db:
            run = db.execute('SELECT run, closed FROM pilot').fetchall()
            if len(run) != 1 or run[0][0] != self.run:
                raise PilotStop('wrong_pilot')
            return {
                'closed': bool(run[0][1]),
                'reserved_requests': db.execute('SELECT COUNT(*) FROM charges').fetchone()[0],
                'confirmed_microusd': db.execute('SELECT COALESCE(SUM(actual),0) FROM charges').fetchone()[0],
                'unsettled_microusd': db.execute('SELECT COALESCE(SUM(reserved),0) FROM charges WHERE actual IS NULL').fetchone()[0],
                'groups_with_paid_requests': db.execute('SELECT COUNT(DISTINCT group_id) FROM charges').fetchone()[0],
            }
