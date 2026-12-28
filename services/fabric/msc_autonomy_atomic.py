"""Atomic local mutation units; never commit the caller's transaction."""
from functools import wraps

def atomic(fn):
    name="msc_"+fn.__module__.rsplit(".",1)[-1]+"_"+fn.__name__
    @wraps(fn)
    def wrapped(con,*args,**kwargs):
        if not con.in_transaction:
            raise RuntimeError("autonomy_transaction_required")
        con.execute("SAVEPOINT "+name)
        try:
            result=fn(con,*args,**kwargs)
        except BaseException:
            con.execute("ROLLBACK TO "+name)
            con.execute("RELEASE "+name)
            raise
        con.execute("RELEASE "+name)
        return result
    return wrapped
