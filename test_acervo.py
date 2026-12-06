from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest

from acervo import Loan, LoanStore, RuleViolation, open_db
from app import create_app


class AcervoTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'test.sqlite3'
        self.app = create_app(self.path)
        result = self.app.test_cli_runner().invoke(args=['init-db', '--demo'])
        self.assertEqual(result.exit_code, 0, result.output)
        self.today = date.today()

    def loan(self):
        return Loan.checkout('1', '1', self.today.isoformat(), self.today)

    def test_checkout_rejects_due_date_in_the_past(self):
        yesterday = self.today - timedelta(days=1)
        with self.assertRaisesRegex(RuleViolation, 'anterior à retirada'):
            Loan.checkout('1', '1', yesterday.isoformat(), self.today)

    def test_checkout_stops_when_borrower_is_missing(self):
        loan = Loan.checkout('1', '999', self.today.isoformat(), self.today)
        with closing(open_db(self.path)) as db:
            with self.assertRaisesRegex(RuleViolation, 'não encontrado'):
                LoanStore(db).register_checkout(loan)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM loan').fetchone()[0], 0)

    def test_only_one_of_two_concurrent_checkouts_succeeds(self):
        gate = Barrier(2, timeout=4)

        def attempt():
            with closing(open_db(self.path)) as db:
                gate.wait()
                try:
                    LoanStore(db).register_checkout(self.loan())
                except RuleViolation as exc:
                    return str(exc)
                return 'saved'

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(attempt) for _ in range(2)]
            outcomes = [job.result() for job in futures]
        self.assertCountEqual(outcomes, ['saved', 'O equipamento já possui uma retirada em aberto.'])
        with closing(open_db(self.path)) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM loan').fetchone()[0], 1)

    def test_duplicate_return_preserves_original_date(self):
        with closing(open_db(self.path)) as db:
            store = LoanStore(db)
            store.register_checkout(self.loan())
            store.register_return(1, self.today)
            with self.assertRaises(RuleViolation):
                store.register_return(1, self.today + timedelta(days=1))
            self.assertEqual(store.history()[0]['returned_on'], self.today.isoformat())

    def test_equipment_can_be_checked_out_again_after_return(self):
        with closing(open_db(self.path)) as db:
            store = LoanStore(db)
            store.register_checkout(self.loan())
            store.register_return(1, self.today)
            store.register_checkout(self.loan())
            newest, oldest = store.history()
            self.assertIsNone(newest['returned_on'])
            self.assertEqual(oldest['returned_on'], self.today.isoformat())

    def test_new_app_instance_reads_the_same_inventory(self):
        first = self.app.test_client()
        first.get('/equipamentos')
        with first.session_transaction() as session:
            token = session['form_token']
        response = first.post('/equipamentos', data={'token': token, 'asset_tag': 'EQ-103', 'name': 'Gravador digital'})
        self.assertEqual(response.status_code, 303)
        restarted = create_app(self.path).test_client()
        self.assertIn('Gravador digital', restarted.get('/equipamentos').get_data(as_text=True))

    def test_borrower_registration_persists(self):
        client = self.app.test_client()
        self.assertEqual(client.get('/solicitantes').status_code, 200)
        with client.session_transaction() as session:
            token = session['form_token']
        response = client.post('/solicitantes', data={'token': token, 'registration': ' mat-003 ', 'name': 'Pessoa Fictícia'})
        self.assertEqual(response.status_code, 303)
        with closing(open_db(self.path)) as db:
            self.assertEqual(db.execute('SELECT name FROM borrower WHERE registration=?', ('MAT-003',)).fetchone()[0], 'Pessoa Fictícia')


if __name__ == '__main__':
    unittest.main()
