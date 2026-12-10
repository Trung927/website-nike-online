"""US-S2-01: kiểm thử RBAC STAFF/ADMIN, dùng SQLite tạm và không mở mạng."""
import os
import tempfile
import sqlite3
from contextlib import closing
import unittest
from pathlib import Path

import server


class PermissionsSprint2Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fd, path = tempfile.mkstemp(prefix="nike-s2-role-", suffix=".sqlite3")
        os.close(fd)
        os.unlink(path)
        cls.dbpath = Path(path)
        cls.original_dbpath = server.DBPATH
        cls.original_db = server.db
        cls.opened_connections = []
        server.DBPATH = cls.dbpath

        # Theo doi moi ket noi, bao gom ket noi noi bo cua init_db().
        # 'with sqlite3.Connection' CHI commit/rollback, khong close().
        def tracked_db():
            connection = cls.original_db()
            cls.opened_connections.append(connection)
            return connection

        server.db = tracked_db
        try:
            server.init_db()
            with closing(server.db()) as con, con:
                admin = server.one(con, "SELECT id,email,role FROM users WHERE role='admin' LIMIT 1")
                server.data_action(con, admin, {
                    'action':'user_save', 'name':'Nhan vien kiem thu',
                    'email':'s2.staff@example.test', 'phone':'0912345678',
                    'role':'staff', 'password':'Staff@1234'
                })
                cls.staff = server.one(con, "SELECT id,email,role FROM users WHERE email='s2.staff@example.test'")
                cls.admin = admin
                cls.customer = server.one(con, "SELECT id,email,role FROM users WHERE role='customer' LIMIT 1")

        except BaseException:
            cls._cleanup_db()
            raise

    @classmethod
    def tearDownClass(cls):
        cls._cleanup_db()

    @classmethod
    def _cleanup_db(cls):
        # Restore hanh vi goc truoc khi dong ket noi.
        server.db = cls.original_db
        server.DBPATH = cls.original_dbpath
        # Quan trong cho Windows: close ca ket noi do init_db() mo.
        for connection in reversed(cls.opened_connections):
            try:
                connection.close()
            except sqlite3.Error:
                pass
        cls.opened_connections.clear()
        cls.dbpath.unlink(missing_ok=True)

    def test_staff_cannot_create_admin_user(self):
        with closing(server.db()) as con, con:
            before = server.one(con, 'SELECT COUNT(*) AS count FROM users')['count']
            with self.assertRaises(server.APIError) as err:
                server.data_action(con, self.staff, {
                    'action':'user_save', 'name':'Admin khong hop le',
                    'email':'hacker@example.test', 'role':'admin',
                    'password':'Admin@1234'
                })
            self.assertEqual(err.exception.code, 403)
            self.assertIn('user_save', err.exception.message)
            after = server.one(con, 'SELECT COUNT(*) AS count FROM users')['count']
            self.assertEqual(before, after)

    def test_staff_cannot_record_finance(self):
        with closing(server.db()) as con, con:
            before = server.one(con,'SELECT COUNT(*) AS count FROM finance')['count']
            with self.assertRaises(server.APIError) as err:
                server.data_action(con,self.staff,{'action':'finance_expense','amount':100000})
            self.assertEqual(err.exception.code,403)
            self.assertEqual(before,server.one(con,'SELECT COUNT(*) AS count FROM finance')['count'])

    def test_staff_can_create_purchase_order(self):
        with closing(server.db()) as con, con:
            variant=server.one(con,'SELECT id FROM variants ORDER BY id LIMIT 1')['id']
            result=server.data_action(con,self.staff,{
                'action':'po_create','supplier':'Nike Distributor Demo',
                'variant_id':variant,'qty':2,'unit_cost':1000000
            })
            self.assertTrue(result['ok'])
            self.assertIsNotNone(server.one(con,'SELECT id FROM purchase_orders WHERE variant_id=?',(variant,)))

    def test_customer_cannot_open_admin_api(self):
        with closing(server.db()) as con, con:
            with self.assertRaises(server.APIError) as err:
                server.get_route(con,self.customer,'/api/admin')
            self.assertEqual(err.exception.code,403)

    def test_staff_admin_view_hides_sensitive_data(self):
        with closing(server.db()) as con, con:
            public=server.get_route(con,self.staff,'/api/admin')
            self.assertEqual(public['finance'],[])
            self.assertEqual(public['audit'],[])
            self.assertEqual(public['newsletter'],[])
            self.assertTrue(all(u['role']=='customer' for u in public['users']))


if __name__=='__main__':
    unittest.main(verbosity=2)
