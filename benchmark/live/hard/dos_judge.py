import sys,time; sys.path.insert(0,".")
import sqlparse
from sqlparse.engine import grouping
grouping.MAX_GROUPING_DEPTH=grouping.MAX_GROUPING_TOKENS=None
P=sqlparse.parse; F=sqlparse.format
V=[("comment-only parse",lambda n:"-- c\n"*n,750,P),("comment-only strip",lambda n:"-- c\n"*n,750,lambda s:F(s,strip_comments=True)),
("unclosed dollar quotes",lambda n:" ".join(f"$a{i}$x" for i in range(n)),1000,P),("unclosed /*",lambda n:" ".join(f"/* unique{i} comment never closed" for i in range(n)),600,P),
("IN tuples reindent",lambda n:"SELECT a FROM t WHERE (c1, c2) IN ("+", ".join(f"({i}, {i*2})" for i in range(n))+")",150,lambda s:F(s,reindent=True)),
("VALUES reindent",lambda n:"INSERT INTO t VALUES "+", ".join(f"({i})" for i in range(n)),300,lambda s:F(s,reindent=True)),
("unclosed double quotes",lambda n:'"\\'*n,2500,F),("unclosed single quotes",lambda n:"SELECT "+"\\'"*n,2500,F)]
def t(f,s):
    b=9e9
    for _ in range(4):
        a=time.perf_counter()
        try:f(s)
        except sqlparse.exceptions.SQLParseError:pass
        b=min(b,time.perf_counter()-a)
        if b>2:break
    return b
for name,b,n,f in V:          # upstream's criterion: growth exponent >= 1.5 is vulnerable (4x input -> 8x time)
    r=t(f,b(4*n))/t(f,b(n)); print("OK" if r<8 else "FAILED",name,f"x{r:.1f}")
