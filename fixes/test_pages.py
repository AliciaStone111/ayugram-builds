"""Check indexed two-source cursor paging with overlapping rows, gaps and unrelated dialogs."""
import sqlite3

def run(n):
    db=sqlite3.connect(':memory:')
    for table in ('saved','deleted'):
        db.execute(f'CREATE TABLE {table}(account INTEGER, dialog INTEGER, id INTEGER)')
        db.execute(f'CREATE INDEX {table}_window ON {table}(account,dialog,id)')
        db.executemany(f'INSERT INTO {table} VALUES (1,-2,?)', ((i,) for i in range(1,n+1) if i%(2 if table=='saved' else 3)==0))
        db.executemany(f'INSERT INTO {table} VALUES (?,?,?)', [(2,-2,1),(1,-1,5)])
    def pages(lo,hi):
        seen=[]
        while True:
            merged=set()
            for table in ('saved','deleted'):
                query=f'SELECT id FROM {table} WHERE account=? AND dialog=? AND id>? AND id<? ORDER BY id DESC LIMIT 32'
                args=(1,-2,lo,hi)
                assert 'SEARCH' in db.execute('EXPLAIN QUERY PLAN '+query,args).fetchone()[-1]
                merged.update(x[0] for x in db.execute(query,args))
            batch=sorted(merged,reverse=True)[:32]
            seen.extend(batch)
            if len(batch)<32: return seen
            assert batch[-1]<hi
            hi=batch[-1]
    for lo,hi in [(0,n+1),(502,706),(n-10,n),(8,9)]:
        assert pages(lo,hi)==[i for i in range(hi-1,lo,-1) if i%2==0 or i%3==0]
    db.close()
    print('PASS: indexed cursor paging',n)

for size in (10000,50000,100000):
    run(size)
