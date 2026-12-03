"""Regression checks for atomic student/account and grade operations."""
import unittest
import importlib.util
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

import pyodbc

from app.models.user import User
from app.repositories.diem_repository import DiemRepository
from app.services.account_service import AccountServiceError
from app.services.sinhvien_service import SinhvienService, SinhvienServiceError
from app.utils import session


class TransactionTests(unittest.TestCase):
    def setUp(self):
        self.connection = MagicMock()
        self.cursor = self.connection.cursor.return_value
        session.set_authenticated(User('GV00000001', 'Admin', None, 'GV00000001', True), self.connection)

    def tearDown(self):
        session.clear_session()

    def statements(self):
        return [str(c.args[0]) for c in self.cursor.execute.call_args_list]

    def test_grade_batch_rolls_back_when_second_row_fails(self):
        writes = []
        def execute(sql, *args):
            if 'sp_Diem_LuuDiem' in sql:
                writes.append(args)
                if len(writes) == 2:
                    raise pyodbc.Error('42000', 'bad row')
            return self.cursor
        self.cursor.execute.side_effect = execute
        with self.assertRaises(pyodbc.Error):
            DiemRepository().save_grades('MH001', 1, [('SV00000001', 4), ('missing', 3)])
        statements = self.statements()
        self.assertIn('BEGIN TRANSACTION', statements[0])
        self.assertIn('ROLLBACK', statements[-1])
        self.assertFalse(any('COMMIT' in s for s in statements))

    def test_grade_batch_commits_after_all_rows(self):
        DiemRepository().save_grades('MH001', 1, [('SV00000001', 4), ('SV00000002', 3)])
        self.assertIn('BEGIN TRANSACTION', self.statements()[0])
        self.assertIn('COMMIT', self.statements()[-1])

    def test_failed_account_creation_is_an_error_and_rolls_back_student(self):
        students, classes, accounts = Mock(), Mock(), Mock()
        students.exists.return_value = False
        classes.exists.return_value = True
        accounts.create_student_account.side_effect = AccountServiceError('Login already exists')
        service = SinhvienService(students, classes, accounts)
        with self.assertRaises(SinhvienServiceError):
            service.create('SV00000999', 'Test', 'Student', 'CNTT01')
        self.assertIn('BEGIN TRANSACTION', self.statements()[0])
        self.assertIn('ROLLBACK', self.statements()[-1])


class VerifierSafetyTests(unittest.TestCase):
    def test_duplicate_student_failure_never_deletes_unowned_row(self):
        path = Path(__file__).resolve().parents[1] / 'docker/verify-person2-integrity.py'
        spec = importlib.util.spec_from_file_location('verify_p2', path)
        verifier = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(verifier)
        service = Mock()
        # First injected-failure check sees no entity; normal fixture creation
        # then encounters a row created concurrently by another operator.
        service.create.side_effect = SinhvienServiceError('Duplicate student')
        sqls = []
        def query(connection, sql, *args):
            sqls.append(sql)
            return [(0,)]
        with patch.dict('os.environ', {'QLDSV_ADMIN_PASSWORD': 'test-only'}), \
                patch.object(verifier, 'open_sql_connection', return_value=Mock()), \
                patch.object(verifier, 'AuthService') as auth, \
                patch.object(verifier, 'SinhvienService', return_value=service), \
                patch.object(verifier, 'query', side_effect=query), \
                patch('builtins.print'):
            auth.return_value.login.return_value.role = 'Admin'
            with self.assertRaises(SinhvienServiceError):
                verifier.main()
        self.assertFalse(any('DELETE dbo.Sinhvien' in sql for sql in sqls))


if __name__ == '__main__':
    unittest.main()
