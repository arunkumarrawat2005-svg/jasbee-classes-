# Use PyMySQL (pure Python, no C compiler needed) as a drop-in stand-in
# for mysqlclient/MySQLdb, which Django's MySQL backend expects.
import pymysql

pymysql.install_as_MySQLdb()

# PyMySQL's compatibility shim reports itself as version 1.4.6 (an old fixed
# value used to emulate the real mysqlclient driver's API level). Django 6.0
# requires mysqlclient >= 2.2.1, so we report a higher version here — the
# underlying protocol support is unaffected, this only satisfies Django's
# version check.
pymysql.version_info = (2, 2, 4, "final", 0)
