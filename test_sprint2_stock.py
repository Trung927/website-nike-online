"""US-S2-02: kiểm thử dữ liệu kho và tính toàn vẹn, dùng SQLite tạm."""
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

import server


class StockAdjustmentSprint2Test(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fd, path = tempfile.mkstemp(prefix='nike-s2-stock-',suffix='.sqlite3')
        os.close(fd)
        os.unlink(path)
        cls.dbpath=Path(path)
        cls.original_dbpath=server.DBPATH
        cls.original_db=server.db
        cls.opened_connections=[]
        server.DBPATH=cls.dbpath

        # sqlite3.Connection duoc su dung trong `with` khong duoc tu dong close.
        # Theo doi cac connection do init_db() va tat ca bai test mo ra.
        def tracked_db():
            connection=cls.original_db()
            cls.opened_connections.append(connection)
            return connection

        server.db=tracked_db
        try:
            server.init_db()
            with closing(server.db()) as con, con:
                cls.admin=server.one(con,"SELECT id,email,role FROM users WHERE role='admin' LIMIT 1")
                cls.customer=server.one(con,"SELECT id,email,role FROM users WHERE role='customer' LIMIT 1")
                cls.variant_id=server.one(con,'SELECT id FROM variants ORDER BY id LIMIT 1')['id']
        except BaseException:
            cls._cleanup_db()
            raise

    @classmethod
    def tearDownClass(cls):
        cls._cleanup_db()

    @classmethod
    def _cleanup_db(cls):
        server.db=cls.original_db
        server.DBPATH=cls.original_dbpath
        for connection in reversed(cls.opened_connections):
            try:
                connection.close()
            except sqlite3.Error:
                pass
        cls.opened_connections.clear()
        cls.dbpath.unlink(missing_ok=True)

    def snapshots(self,con):
        stock=server.one(con,'SELECT stock FROM variants WHERE id=?',(self.variant_id,))['stock']
        log=server.one(con,'SELECT COUNT(*) AS n FROM stock_log WHERE variant_id=?',(self.variant_id,))['n']
        audit=server.one(con,"SELECT COUNT(*) AS n FROM audit WHERE action='stock_adjust'")['n']
        return stock,log,audit

    def assert_bad_adjustment(self,qty,reason,expected_code=400):
        with closing(server.db()) as con, con:
            before=self.snapshots(con)
            with self.assertRaises(server.APIError) as err:
                server.data_action(con,self.admin,{
                    'action':'stock_adjust','variant_id':self.variant_id,
                    'stock':qty,'reason':reason
                })
            self.assertEqual(err.exception.code,expected_code)
            self.assertEqual(before,self.snapshots(con),'Không được ghi kho/log/audit khi dữ liệu sai')

    def test_negative_stock_rejected(self):
        self.assert_bad_adjustment(-1,'Kiểm kê âm')

    def test_fractional_stock_rejected(self):
        self.assert_bad_adjustment(2.5,'Kiểm kê định kỳ')

    def test_boolean_stock_rejected(self):
        self.assert_bad_adjustment(True,'Kiểm kê định kỳ')

    def test_non_numeric_stock_rejected(self):
        self.assert_bad_adjustment('hai','Kiểm kê định kỳ')

    def test_short_or_blank_reason_rejected(self):
        self.assert_bad_adjustment(20,'  a ')
        self.assert_bad_adjustment(20,'     ')

    def test_stock_must_actually_change(self):
        with closing(server.db()) as con, con:
            old=self.snapshots(con)[0]
        self.assert_bad_adjustment(old,'Kiểm kê định kỳ')

    def test_customer_cannot_adjust_stock(self):
        with closing(server.db()) as con, con:
            before=self.snapshots(con)
            with self.assertRaises(server.APIError) as err:
                server.data_action(con,self.customer,{
                    'action':'stock_adjust','variant_id':self.variant_id,
                    'stock':25,'reason':'Kiểm kê hợp lệ'
                })
            self.assertEqual(err.exception.code,403)
            self.assertEqual(before,self.snapshots(con))

    def test_valid_adjustment_updates_stock_and_logs_once(self):
        with closing(server.db()) as con, con:
            old=self.snapshots(con)
            target=old[0]+3
            result=server.data_action(con,self.admin,{
                'action':'stock_adjust','variant_id':self.variant_id,
                'stock':str(target),'reason':' Kiểm kê cuối ngày '
            })
            self.assertTrue(result['ok'])
            now=self.snapshots(con)
            self.assertEqual(now,(target,old[1]+1,old[2]+1))
            log=server.one(con,'SELECT delta,reason FROM stock_log WHERE variant_id=? ORDER BY id DESC LIMIT 1',(self.variant_id,))
            self.assertEqual(log['delta'],3)
            self.assertEqual(log['reason'],'Kiểm kê cuối ngày')


if __name__=='__main__':
    unittest.main(verbosity=2)
